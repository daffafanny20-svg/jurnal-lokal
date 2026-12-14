import os
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from backend.app.db import get_db
from backend.app.models import Project, SectionContent, OutlineNode, Source, ProjectSource, UserProfile
from backend.app.export.docx_builder import DocxBuilder
from backend.app.export.qa import QualityAssurance
from backend.app.citations.zotero_web import build_zotero_client_for_user, persist_zotero_keys_for_user
from backend.app.citations.mendeley_web import build_mendeley_client_for_user, persist_mendeley_ids_for_user
from backend.app.citations.zotero_local import ZoteroLocalClient


def _clean_docx_punct(s: str) -> str:
    if not isinstance(s, str):
        return s
    s = re.sub(r'\s+([.,;:!?])', r'\1', s)
    return re.sub(r' {2,}', ' ', s)


def _clean_all_doc_runs(doc):
    for p in doc.paragraphs:
        if p.text and (re.search(r"\s+([.,;:!?])", p.text) or re.search(r"\[\^\d+", p.text)):
            fixed = re.sub(r"\s*\[\^\d+(?:\s*,\s*\d+)*\]", "", p.text)
            fixed = re.sub(r"\s+([.,;:!?])", r"\1", fixed)
            fixed = re.sub(r" {2,}", " ", fixed)
            if p.runs:
                p.runs[0].text = fixed
                for r in p.runs[1:]:
                    r.text = ""


def _resolve_best_citation_page(source_obj, context_sentence: str = "") -> str | None:
    """Cari nomor halaman paling akurat dari: (1) Pasal di kalimat (jika UU), (2) pencocokan teks PDF lokal, (3) metadata source.pages."""
    import os, re
    src_type = (getattr(source_obj, "type", "") or "").lower()
    origin_db = (getattr(source_obj, "origin_db", "") or "").lower()

    # 1. Jika Peraturan / UU: ekstrak Pasal/Ayat dari kalimat yang mengutipnya
    if src_type in ("statute", "legislation", "regulation") or origin_db in ("jdih_bpk", "peraturan_go_id"):
        m_pasal = re.search(r"(Pasal\s+\d+[A-Za-z]?(?:\s+ayat\s*\(\d+\))?)", context_sentence or "", flags=re.IGNORECASE)
        if m_pasal:
            return m_pasal.group(1)
        return None

    # 2. Cek file PDF lokal (baik hasil download maupun user_upload) untuk mencocokkan halaman spesifik
    raw = getattr(source_obj, "raw", None) or {}
    flags = getattr(source_obj, "flags", None) or {}
    pdf_candidates = [
        flags.get("local_file"),
        raw.get("saved_path"),
        os.path.join("backend", "data", "pdfs", f"source_{getattr(source_obj, 'id', 0)}.pdf"),
    ]
    pdf_path = next((p for p in pdf_candidates if p and os.path.exists(p) and str(p).lower().endswith(".pdf")), None)

    if pdf_path:
        try:
            from pypdf import PdfReader
            reader = PdfReader(pdf_path)
            total_pages = len(reader.pages)
            # Coba cocokkan kata kunci unik dari kalimat kutipan ke halaman PDF tertentu
            words = [w.lower() for w in re.findall(r"[a-zA-Z\u00C0-\u024F]{5,}", context_sentence or "") if w.lower() not in {"dalam", "untuk", "dengan", "bahwa", "adalah", "sebagai", "terhadap", "menurut", "secara", "dapat", "harus"}]
            if words and total_pages > 0:
                best_page = 1
                best_hits = 0
                for idx, page in enumerate(reader.pages[:30], start=1):
                    ptxt = (page.extract_text() or "").lower()
                    if not ptxt:
                        continue
                    hits = sum(1 for w in set(words) if w in ptxt)
                    if hits > best_hits:
                        best_hits = hits
                        best_page = idx
                if best_hits >= 2:
                    # Cek apakah halaman PDF punya nomor halaman jurnal tercetak (misal halaman pertama = 112 -> halaman ke-3 = 114)
                    first_txt = reader.pages[0].extract_text() or ""
                    m_start = re.search(r"(?:pp\.|hlm\.|hal\.)\s*(\d{1,4})\s*[-?]\s*\d{1,4}", first_txt, flags=re.IGNORECASE)
                    if m_start:
                        offset = int(m_start.group(1)) - 1
                        return str(offset + best_page)
                    return str(best_page)
            # Jika tidak ketemu kata kunci spesifik, kembalikan rentang halaman metadata atau 1-total_pages
            if getattr(source_obj, "pages", None):
                return str(source_obj.pages)
            if total_pages > 1:
                return f"1-{total_pages}"
        except Exception:
            pass

    if getattr(source_obj, "pages", None):
        return str(source_obj.pages)
    return None

from backend.app.auth.supabase_auth import get_current_user_optional, require_active_plan_for_project, require_project_access

router = APIRouter(
    prefix="/api/projects/{project_id}/export",
    tags=["export"],
    dependencies=[Depends(require_project_access), Depends(require_active_plan_for_project)],
)


# ==============================================================================
# Audit QA Pra-Ekspor & Pratinjau Struktur + Estimasi Halaman (Adaptif doc_type)
# ==============================================================================
@router.get("/qa-report")
def get_pre_export_qa_report(project_id: int, db: Session = Depends(get_db)):
    import math as _qa_math
    import re as _qa_re

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    dtype = (project.doc_type or "skripsi").lower().strip()
    settings = project.project_settings if isinstance(project.project_settings, dict) else {}
    custom_rqs = [q.strip() for q in (settings.get("research_questions") or []) if q and q.strip()]

    nodes = (
        db.query(OutlineNode)
        .filter(OutlineNode.project_id == project_id)
        .order_by(OutlineNode.order, OutlineNode.id)
        .all()
    )
    selected_sources = (
        db.query(Source)
        .join(ProjectSource, ProjectSource.source_id == Source.id)
        .filter(ProjectSource.project_id == project_id, ProjectSource.state == "selected")
        .all()
    )

    words_per_page = 400 if dtype == "jurnal" else 260
    front_back_pages = 1 if dtype == "jurnal" else (2 if dtype == "makalah" else 5)

    sections_preview = []
    checks = []
    score = 100

    def add_check(level: str, category: str, message: str, penalty: int = 0):
        nonlocal score
        checks.append({"level": level, "category": category, "message": message})
        score = max(0, score - penalty)

    total_words = 0
    total_footnotes = 0
    empty_nodes = []
    md_leak_nodes = []
    bodynote_nodes = []
    jurnal_forbidden_fn_nodes = []
    discussion_subheadings = 0

    bodynote_re = _qa_re.compile(
        r"\([A-Z][A-Za-z?-?'\-]+(?:\s+(?:dkk\.|et\s+al\.|dan\s+[A-Z][A-Za-z?-?'\-]+))?,\s*(?:19|20)\d{2}[a-z]?(?::\s*\d+(?:-\d+)?)?\)"
    )

    for n in nodes:
        sec = db.query(SectionContent).filter(SectionContent.node_id == n.id).first()
        md = (sec.content_md or "").strip() if sec else ""
        wc = len(md.split()) if md else 0
        fn_matches = _qa_re.findall(r"\[\^(\d+)\]", md)
        fn_count = len(fn_matches)
        est_pages = round(wc / words_per_page, 1) if wc > 0 else 0.0

        total_words += wc
        total_footnotes += fn_count

        sec_status = (getattr(sec, "status", None) or ("done" if wc > 0 else "empty")) if sec else "empty"
        sections_preview.append({
            "node_id": n.id,
            "order": n.order,
            "title": n.title,
            "kind": n.kind,
            "status": sec_status,
            "word_count": wc,
            "footnote_count": fn_count,
            "est_pages": est_pages,
        })

        if wc == 0:
            empty_nodes.append(n.title)
            continue

        # Cek sisa Markdown '**' ganjil di baris judul atau tabel pipe mentah
        has_md_leak = False
        for ln in md.splitlines():
            st = ln.strip()
            if _qa_re.match(r"^(?:#{1,4}\s+|[A-E]\.\s+|\d+\.\s+)", st) and "**" in st:
                has_md_leak = True
                break
            if st.count("**") % 2 == 1:
                has_md_leak = True
                break
        if has_md_leak:
            md_leak_nodes.append(n.title)

        # Cek kebocoran sitasi bodynote (Nama, 2020)
        if bodynote_re.search(md):
            bodynote_nodes.append(n.title)

        # Aturan khusus Jurnal: ABSTRAK dan SIMPULAN tidak boleh ada footnote
        title_up = (n.title or "").upper()
        if dtype == "jurnal" and ("ABSTRAK" in title_up or "SIMPULAN" in title_up or "KESIMPULAN" in title_up):
            if fn_count > 0:
                jurnal_forbidden_fn_nodes.append(f"{n.title} ({fn_count} footnote)")

        # Hitung subjudul pembahasan untuk cek keselarasan dengan Rumusan Masalah
        if (n.kind or "").lower() == "discussion" or "PEMBAHASAN" in title_up:
            sub_h = _qa_re.findall(r"(?m)^(?:#{2,3}\s+|[A-E]\.\s+|\d+\.\d+\s+).+", md)
            discussion_subheadings += len(sub_h)

    est_total_pages = front_back_pages + _qa_math.ceil(total_words / words_per_page) if total_words > 0 else 0

    # 1. Kelengkapan Outline & Bab
    if not nodes:
        add_check("error", "Struktur", "Outline proyek masih kosong. Susun outline terlebih dahulu.", 40)
    elif empty_nodes:
        add_check(
            "error",
            "Kelengkapan Bab",
            f"Masih ada {len(empty_nodes)} bagian yang belum ditulis: {', '.join(empty_nodes[:4])}" + ("..." if len(empty_nodes) > 4 else ""),
            min(35, len(empty_nodes) * 12),
        )
    else:
        add_check("pass", "Kelengkapan Bab", f"Seluruh {len(nodes)} bagian/bab sudah terisi draf naskah.", 0)

    # 2. Sumber Terpilih & Sitasi Footnote
    if len(selected_sources) == 0:
        add_check("error", "Referensi", "Belum ada sumber referensi yang dipilih (selected) untuk Daftar Pustaka.", 20)
    else:
        incomplete_meta = [s.title[:45] for s in selected_sources if not s.year or not (s.venue or s.publisher)]
        if incomplete_meta:
            add_check(
                "warning",
                "Metadata Referensi",
                f"{len(incomplete_meta)} dari {len(selected_sources)} sumber terpilih belum memiliki tahun atau nama jurnal/penerbit lengkap.",
                6,
            )
        else:
            add_check("pass", "Referensi", f"{len(selected_sources)} sumber referensi terpilih memiliki metadata dasar lengkap.", 0)

    if total_words > 0 and total_footnotes == 0:
        add_check("warning", "Sitasi Footnote", "Belum ditemukan penanda footnote [^n] di seluruh naskah.", 15)
    elif total_footnotes > 0:
        add_check("pass", "Sitasi Footnote", f"Terdapat {total_footnotes} kutipan footnote [^n] tersebar di naskah.", 0)

    # 3. Kebocoran Bodynote & Sisa Markdown
    if bodynote_nodes:
        add_check(
            "warning",
            "Gaya Sitasi",
            f"Terdeteksi potensi kutipan bodynote '(Nama, Tahun)' pada: {', '.join(bodynote_nodes)}. Pastikan memakai footnote [^n].",
            8,
        )
    else:
        add_check("pass", "Gaya Sitasi", "Tidak terdeteksi kebocoran kutipan bodynote '(Nama, Tahun)'.", 0)

    if md_leak_nodes:
        add_check(
            "warning",
            "Format Markdown",
            f"Terdapat sisa tanda bintang '**' tidak berpasangan/di judul pada: {', '.join(md_leak_nodes)}.",
            6,
        )
    else:
        add_check("pass", "Format Markdown", "Struktur tanda Markdown bersih (tidak ada '**' bocor).", 0)

    # 4. Validasi Adaptif per Jenis Dokumen (Jurnal / Makalah / Skripsi)
    title_words = len((project.title or "").split())
    if dtype == "jurnal":
        if title_words < 4 or title_words > 18:
            add_check(
                "warning",
                "Judul Artikel Jurnal",
                f"Judul artikel saat ini ({title_words} kata) sebaiknya berkisar 8-16 kata agar spesifik sesuai standar jurnal.",
                6,
            )
        else:
            add_check("pass", "Judul Artikel Jurnal", f"Panjang judul artikel ({title_words} kata) sudah proporsional.", 0)

        if jurnal_forbidden_fn_nodes:
            add_check(
                "warning",
                "Aturan Jurnal",
                f"Footnote ditemukan di bagian yang seharusnya steril dari kutipan: {', '.join(jurnal_forbidden_fn_nodes)}.",
                8,
            )

        j_authors = settings.get("journal_authors") or []
        if not j_authors and not project.author_name:
            add_check("warning", "Identitas Penulis", "Data penulis jurnal (Nama, Afiliasi, Email) belum lengkap.", 5)

    elif dtype == "makalah":
        missing_cov = []
        if not project.author_name: missing_cov.append("Nama Penulis")
        if not project.student_id: missing_cov.append("NIM")
        if not settings.get("course_name"): missing_cov.append("Mata Kuliah")
        if not project.advisor_1: missing_cov.append("Dosen Pengampu")
        if missing_cov:
            add_check("warning", "Sampul Makalah", f"Identitas sampul makalah belum lengkap: {', '.join(missing_cov)}.", 6)
        else:
            add_check("pass", "Sampul Makalah", "Identitas sampul makalah (Nama, NIM, Mata Kuliah, Dosen) sudah lengkap.", 0)

    else:  # skripsi
        missing_cov = []
        if not project.author_name: missing_cov.append("Nama Penulis")
        if not project.student_id: missing_cov.append("NIM")
        if not project.advisor_1: missing_cov.append("Dosen Pembimbing 1")
        if not project.study_program: missing_cov.append("Program Studi")
        if missing_cov:
            add_check("warning", "Sampul Skripsi", f"Identitas sampul skripsi belum lengkap: {', '.join(missing_cov)}.", 6)
        else:
            add_check("pass", "Sampul Skripsi", "Identitas sampul skripsi sudah lengkap.", 0)

    if custom_rqs and discussion_subheadings > 0 and discussion_subheadings < len(custom_rqs):
        add_check(
            "warning",
            "Keselarasan Rumusan Masalah",
            f"Terdapat {len(custom_rqs)} Rumusan Masalah, namun baru terdeteksi {discussion_subheadings} sub-judul di bagian Pembahasan.",
            6,
        )

    verdict = "Siap Ekspor" if score >= 85 and not empty_nodes else ("Perlu Perhatian" if score >= 60 else "Belum Siap Ekspor")

    return {
        "project_id": project.id,
        "doc_type": dtype,
        "title": project.title,
        "score": score,
        "verdict": verdict,
        "summary": {
            "total_sections": len(nodes),
            "filled_sections": len(nodes) - len(empty_nodes),
            "total_words": total_words,
            "est_pages": est_total_pages,
            "selected_sources": len(selected_sources),
            "total_footnotes": total_footnotes,
            "research_questions_count": len(custom_rqs),
        },
        "checks": checks,
        "sections": sections_preview,
    }


@router.get("/zotero/status")
async def check_zotero_status(
    project_id: int,
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    web_client = build_zotero_client_for_user(current_user)
    cred_status = await web_client.verify_credentials()
    return {
        "configured": web_client.is_configured,
        "user_id": web_client.user_id or None,
        "collection_key": web_client.collection_key or None,
        "verification": cred_status,
    }


@router.post("/sync/zotero")
async def sync_to_zotero(
    project_id: int,
    mode: str = Query("auto", description="auto | web | local | bibtex"),
    source_id: Optional[int] = Query(None, description="Opsional: sinkronkan satu sumber spesifik"),
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    query = (
        db.query(Source)
        .join(ProjectSource)
        .filter(ProjectSource.project_id == project_id, ProjectSource.state == "selected")
    )
    if source_id is not None:
        query = query.filter(Source.id == source_id)

    sources = query.all()
    if not sources:
        return {
            "status": "no_sources",
            "synced": 0,
            "message": "Tidak ada sumber terpilih untuk disinkronkan.",
        }

    # Tetap buat cadangan file BibTeX lokal
    output_dir = "exports"
    os.makedirs(output_dir, exist_ok=True)
    sync_file = os.path.join(output_dir, f"zotero_sync_project_{project_id}.bib")

    bibtex_entries = []
    for s in sources:
        bibtex_key = f"ref_{s.id}_{abs(hash(s.title)) % 10000}"
        authors_bib = (
            " and ".join([f"{a.get('family', '')}, {a.get('given', '')}".strip(", ") for a in s.authors])
            if s.authors
            else "Unknown"
        )
        is_book = (s.type or "").lower() in ("book", "monograph", "edited-book", "reference-book")
        if is_book:
            entry = (
                f"@book{{{bibtex_key},\n"
                f"  title={{{s.title}}},\n"
                f"  author={{{authors_bib}}},\n"
                f"  year={{{s.year or ''}}},\n"
                f"  publisher={{{s.publisher or ''}}},\n"
                f"  address={{{s.city or ''}}},\n"
                f"  pages={{{s.pages or ''}}},\n"
                f"  url={{{s.url or ''}}}\n"
                f"}}"
            )
        else:
            entry = (
                f"@article{{{bibtex_key},\n"
                f"  title={{{s.title}}},\n"
                f"  author={{{authors_bib}}},\n"
                f"  year={{{s.year or ''}}},\n"
                f"  journal={{{s.venue or s.publisher or ''}}},\n"
                f"  volume={{{s.volume or ''}}},\n"
                f"  number={{{s.issue or ''}}},\n"
                f"  pages={{{s.pages or ''}}},\n"
                f"  doi={{{s.doi or ''}}},\n"
                f"  url={{{s.url or ''}}}\n"
                f"}}"
            )
        bibtex_entries.append(entry)

    with open(sync_file, "w", encoding="utf-8") as f:
        f.write("\n\n".join(bibtex_entries))

    # 1. Push ke Zotero Web API v3 (akun Zotero milik user yang login)
    if mode in ("auto", "web"):
        web_client = build_zotero_client_for_user(current_user)
        if web_client.is_configured:
            web_res = await web_client.push_sources(sources, deduplicate=True)
            persist_zotero_keys_for_user(
                db,
                sources,
                web_client.user_id,
                web_res.get("item_keys_by_source_id") or {},
            )
            if web_res["ok"]:
                return {
                    "status": "ok",
                    "target": "zotero_web",
                    "synced": web_res["synced"],
                    "skipped_duplicates": web_res["skipped"],
                    "created_keys": web_res["created_keys"],
                    "file": sync_file,
                    "message": (
                        f"Berhasil masuk ke Zotero Web API ({web_res['synced']} item baru"
                        + (f", {web_res['skipped']} sudah ada di Zotero" if web_res["skipped"] else "")
                        + "). Tekan tombol Sync di aplikasi Zotero Desktop jika belum muncul otomatis."
                    ),
                }
            if mode == "web":
                return {
                    "status": "error",
                    "target": "zotero_web",
                    "synced": web_res["synced"],
                    "errors": web_res["errors"],
                    "file": sync_file,
                    "message": f"Gagal sinkron ke Zotero Web API: {'; '.join(web_res['errors'])}",
                }

    # 2. Fallback ke Zotero Desktop lokal (port 23119)
    if mode in ("auto", "local"):
        local_client = ZoteroLocalClient(user=current_user)
        local_res = await local_client.push_sources(sources)
        if local_res["ok"]:
            return {
                "status": "ok",
                "target": "zotero_local",
                "synced": local_res["synced"],
                "file": sync_file,
                "message": f"Berhasil dikirim langsung ke Zotero Desktop ({local_res['synced']} item).",
            }
        if mode == "local":
            return {
                "status": "error",
                "target": "zotero_local",
                "synced": 0,
                "errors": local_res["errors"],
                "file": sync_file,
                "message": "Zotero Desktop tidak merespons di port 23119. Pastikan aplikasi Zotero terbuka.",
            }

    return {
        "status": "error",
        "target": "bibtex_only",
        "synced": 0,
        "file": sync_file,
        "message": "Kredensial Zotero Web API tidak valid/kosong dan Zotero Desktop tidak aktif. Cadangan disimpan ke file .bib.",
    }


@router.post("/sync/mendeley")
async def sync_to_mendeley(
    project_id: int,
    source_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    """Sinkronisasi sumber terpilih proyek ke akun Mendeley milik user yang login (OAuth 2.0)."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    if source_id is not None:
        sources = db.query(Source).filter(Source.id == source_id).all()
    else:
        sources = (
            db.query(Source)
            .join(ProjectSource, Source.id == ProjectSource.source_id)
            .filter(ProjectSource.project_id == project_id, ProjectSource.state == "selected")
            .all()
        )
    if not sources:
        raise HTTPException(status_code=400, detail="Tidak ada sumber terpilih untuk disinkronkan ke Mendeley.")

    m_client = build_mendeley_client_for_user(current_user, db=db)
    if not m_client.is_configured:
        return {
            "status": "error",
            "target": "mendeley_web",
            "synced": 0,
            "message": "Akun Mendeley Anda belum tersambung. Buka Pengaturan Profil dan klik 'Sambungkan Mendeley' terlebih dahulu.",
        }

    m_res = await m_client.push_sources(sources, deduplicate=True)
    persist_mendeley_ids_for_user(
        db,
        sources,
        m_client.profile_id,
        m_res.get("item_ids_by_source_id") or {},
    )
    if m_res["ok"]:
        return {
            "status": "ok",
            "target": "mendeley_web",
            "synced": m_res["synced"],
            "skipped_duplicates": m_res["skipped"],
            "created_ids": m_res["created_ids"],
            "message": (
                f"Berhasil masuk ke Mendeley Cloud ({m_res['synced']} item baru"
                + (f", {m_res['skipped']} sudah ada di Mendeley" if m_res["skipped"] else "")
                + "). Buka Mendeley Reference Manager / Mendeley Cite untuk melihat pustaka Anda."
            ),
        }
    return {
        "status": "error",
        "target": "mendeley_web",
        "synced": m_res["synced"],
        "errors": m_res["errors"],
        "message": f"Gagal sinkron ke Mendeley API: {'; '.join(m_res['errors'])}",
    }


@router.get("/{format}/report")
def get_qa_report(project_id: int, format: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    section_rows = (
        db.query(OutlineNode, SectionContent)
        .join(SectionContent, OutlineNode.id == SectionContent.node_id)
        .filter(OutlineNode.project_id == project_id)
        .order_by(OutlineNode.order)
        .all()
    )
    source_rows = (
        db.query(Source, ProjectSource)
        .join(ProjectSource, Source.id == ProjectSource.source_id)
        .filter(ProjectSource.project_id == project_id, ProjectSource.state == "selected")
        .all()
    )

    sections_data = [{"title": node.title, "content_md": sec.content_md or ""} for node, sec in section_rows]
    sources_data = [{"title": src.title, "role": ps.role} for src, ps in source_rows]

    qa = QualityAssurance()
    return qa.run_qa_check({"doc_type": project.doc_type}, sections_data, sources_data)


@router.get("/{format}")
async def export_project(
    project_id: int,
    format: str,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    section_rows = (
        db.query(OutlineNode, SectionContent)
        .outerjoin(SectionContent, OutlineNode.id == SectionContent.node_id)
        .filter(OutlineNode.project_id == project_id)
        .order_by(OutlineNode.order)
        .all()
    )
    sections_data = [
        {"title": node.title, "content": sec.content_md.strip()}
        for node, sec in section_rows
        if sec and sec.content_md and sec.content_md.strip() and "[Bagian ini belum ditulis]" not in sec.content_md
    ]
    if not sections_data:
        raise HTTPException(status_code=400, detail="Belum ada bab yang ditulis untuk diekspor.")

    selected_sources = (
        db.query(Source)
        .join(ProjectSource, Source.id == ProjectSource.source_id)
        .filter(ProjectSource.project_id == project_id, ProjectSource.state == "selected")
        .all()
    )

    settings_dict = dict(project.project_settings or {})
    citation_manager = str(settings_dict.get("citation_manager") or "zotero").strip().lower()
    if citation_manager not in ("zotero", "mendeley"):
        citation_manager = "zotero"

    # Auto-sync sumber terpilih ke jalur reference manager aktif proyek (Zotero ATAU Mendeley)
    # agar setiap footnote di .docx memakai URI item asli milik user & siap diedit di Word.
    active_zotero_uid = ""
    active_mendeley_pid = ""
    if citation_manager == "mendeley":
        m_client = build_mendeley_client_for_user(current_user, db=db)
        if m_client.is_configured:
            active_mendeley_pid = m_client.profile_id
            missing_for_user = [
                s for s in selected_sources
                if not (
                    isinstance(s.raw, dict)
                    and isinstance(s.raw.get("mendeley_by_user"), dict)
                    and active_mendeley_pid in s.raw.get("mendeley_by_user", {})
                )
            ]
            if missing_for_user:
                try:
                    auto_res = await m_client.push_sources(missing_for_user, deduplicate=True)
                    persist_mendeley_ids_for_user(
                        db,
                        missing_for_user,
                        active_mendeley_pid,
                        auto_res.get("item_ids_by_source_id") or {},
                    )
                except Exception as exc:
                    print(f"[Export Auto-Mendeley Sync Warning] {exc}", flush=True)
    else:
        web_client = build_zotero_client_for_user(current_user)
        if web_client.is_configured:
            active_zotero_uid = web_client.user_id
            missing_for_user = [
                s for s in selected_sources
                if not (isinstance(s.raw, dict) and isinstance(s.raw.get("zotero_by_user"), dict) and active_zotero_uid in s.raw.get("zotero_by_user", {}))
            ]
            if missing_for_user:
                try:
                    auto_res = await web_client.push_sources(missing_for_user, deduplicate=True)
                    persist_zotero_keys_for_user(
                        db,
                        missing_for_user,
                        active_zotero_uid,
                        auto_res.get("item_keys_by_source_id") or {},
                    )
                except Exception as exc:
                    print(f"[Export Auto-Zotero Sync Warning] {exc}", flush=True)

    sources_dicts = [
        {
            "id": s.id,
            "type": s.type,
            "authors": s.authors or [],
            "title": s.title,
            "venue": s.venue,
            "volume": s.volume,
            "issue": s.issue,
            "pages": s.pages,
            "year": s.year,
            "publisher": s.publisher,
            "city": s.city,
            "doi": s.doi,
            "url": s.url,
            "origin_db": s.origin_db,
            "flags": s.flags or {},
            "raw": s.raw or {},
        }
        for s in selected_sources
    ]

    output_dir = "exports"
    os.makedirs(output_dir, exist_ok=True)

    project_meta = {
        "title": project.title,
        "doc_type": project.doc_type,
        "author_name": project.author_name,
        "journal_authors": (project.project_settings or {}).get("journal_authors", []),
        "student_id": project.student_id,
        "course_name": settings_dict.get("course_name", ""),
        "advisor_1": project.advisor_1,
        "advisor_2": project.advisor_2,
        "study_program": project.study_program,
        "faculty": project.faculty,
        "university": project.university,
        "city": project.city,
        "month_year": project.month_year,
        "cover_logo": settings_dict.get("cover_logo", "uin_satu_default.png"),
        "cover_logo_size_cm": settings_dict.get("cover_logo_size_cm", 7.01),
        "research_type": project.research_type or "literature",
        "research_inputs": settings_dict.get("research_inputs", []),
        "citation_manager": citation_manager,
        "zotero_user_id": active_zotero_uid,
        "mendeley_profile_id": active_mendeley_pid,
    }

    if format == "docx":
        docx_path = os.path.join(output_dir, f"project_{project_id}.docx")
        builder = DocxBuilder(project_meta, sections_data, sources=sources_dicts)
        builder.build(docx_path)
        return FileResponse(
            docx_path,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=f"{(project.doc_type or 'dokumen').lower().strip()}_{project_id}.docx",
        )

    raise HTTPException(status_code=400, detail="Format ekspor tidak didukung. Saat ini hanya tersedia format Microsoft Word (.docx).")
