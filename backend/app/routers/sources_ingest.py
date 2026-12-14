import asyncio
import os
import re
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from sqlalchemy.orm import Session
from backend.app.auth.security import validate_safe_public_url
from backend.app.auth.subscription_guard import _require_authenticated_if_enabled
from backend.app.auth.supabase_auth import assert_project_owner, get_current_user_optional
from backend.app.config import settings
from backend.app.db import get_db
from backend.app.models import Source, ProjectSource, Project, UserProfile
from backend.app.sources.base import SourceDTO

from backend.app.citations.zotero_local import ZoteroLocalClient

async def _auto_push_to_zotero(
    src_obj: Source,
    current_user: Optional[UserProfile] = None,
    db: Optional[Session] = None,
) -> bool:
    try:
        raw_meta = src_obj.raw if isinstance(src_obj.raw, dict) else {}
        flags_meta = raw_meta.get("flags") if isinstance(raw_meta.get("flags"), dict) else {}
        isbn_val = getattr(src_obj, "isbn", None) or raw_meta.get("isbn") or flags_meta.get("isbn")
        edition_val = raw_meta.get("edition") or flags_meta.get("edition")

        zclient = ZoteroLocalClient()
        payload = {
            "id": src_obj.id,
            "isbn": isbn_val,
            "edition": edition_val,
            "doi": src_obj.doi,
            "title": src_obj.title,
            "authors": src_obj.authors or [],
            "year": src_obj.year,
            "type": src_obj.type or "book",
            "venue": src_obj.venue,
            "volume": src_obj.volume,
            "issue": src_obj.issue,
            "pages": src_obj.pages,
            "publisher": src_obj.publisher,
            "city": src_obj.city,
            "url": src_obj.oa_url or src_obj.url,
            "oa_url": src_obj.oa_url,
            "abstract": src_obj.abstract,
            "language": src_obj.language or "id",
        }
        from backend.app.citations.zotero_web import build_zotero_client_for_user, persist_zotero_keys_for_user
        wclient = build_zotero_client_for_user(current_user)
        web_ok = False
        if wclient.is_configured:
            wres = await wclient.push_sources([src_obj], deduplicate=True)
            persist_zotero_keys_for_user(
                db,
                [src_obj],
                wclient.user_id,
                wres.get("item_keys_by_source_id") or {},
            )
            web_ok = bool(wres.get("ok"))
        local_ok = False
        if not web_ok:
            local_ok = await zclient.push_source(payload)
        return web_ok or local_ok
    except Exception as exc:
        print(f"[Auto-Zotero Sync Warning] {exc}")
        return False


async def _auto_push_to_mendeley(
    src_obj: Source,
    current_user: Optional[UserProfile] = None,
    db: Optional[Session] = None,
) -> bool:
    try:
        from backend.app.citations.mendeley_web import build_mendeley_client_for_user, persist_mendeley_ids_for_user
        mclient = build_mendeley_client_for_user(current_user, db=db)
        if not mclient.is_configured:
            return False
        mres = await mclient.push_sources([src_obj], deduplicate=True)
        persist_mendeley_ids_for_user(
            db,
            [src_obj],
            mclient.profile_id,
            mres.get("item_ids_by_source_id") or {},
        )
        return bool(mres.get("ok"))
    except Exception as exc:
        print(f"[Auto-Mendeley Sync Warning] {exc}")
        return False


async def _auto_push_to_citation_manager(
    src_obj: Source,
    project_obj: Optional[Project] = None,
    current_user: Optional[UserProfile] = None,
    db: Optional[Session] = None,
) -> tuple[str, bool]:
    ps = (project_obj.project_settings if project_obj and isinstance(project_obj.project_settings, dict) else {}) or {}
    cm = str(ps.get("citation_manager") or "zotero").strip().lower()
    if cm == "mendeley":
        ok = await _auto_push_to_mendeley(src_obj, current_user=current_user, db=db)
        return "mendeley", ok
    ok = await _auto_push_to_zotero(src_obj, current_user=current_user, db=db)
    return "zotero", ok

router = APIRouter(prefix="/api/sources", tags=["sources"])


class ManualUserSourceIn(BaseModel):
    project_id: int
    title: str
    authors_text: str = ""
    year: Optional[int] = None
    source_type: str = "book"  # book | journal-article | statute
    venue: Optional[str] = None
    publisher: Optional[str] = None
    volume: Optional[str] = None
    issue: Optional[str] = None
    city: Optional[str] = None
    doi: Optional[str] = None
    journal_category: Optional[str] = None
    pages: Optional[str] = None
    url: Optional[str] = None
    excerpt: Optional[str] = None


def _parse_authors_string(raw_authors: str) -> list[dict]:
    if not raw_authors or not raw_authors.strip():
        return []
    result = []
    for part in re.split(r"[;\n]+|(?:\s+dan\s+)|(?:\s*&\s*)", raw_authors.strip()):
        name = part.strip()
        if not name:
            continue
        if "," in name:
            fam, giv = [x.strip() for x in name.split(",", 1)]
            result.append({"given": giv, "family": fam})
        else:
            tokens = name.split()
            if len(tokens) == 1:
                result.append({"given": "", "family": tokens[0]})
            else:
                result.append({"given": " ".join(tokens[:-1]), "family": tokens[-1]})
    return result


def _extract_pdf_page_map(file_path: str, start_page: int = 1, use_layout_md: bool = False) -> dict[str, str]:
    """Ekstrak teks tiap halaman PDF secara cepat (PyMuPDF default; opsional PyMuPDF4LLM untuk layout tabel)."""
    page_map: dict[str, str] = {}
    if use_layout_md:
        try:
            import pymupdf4llm
            chunks = pymupdf4llm.to_markdown(file_path, page_chunks=True)
            if isinstance(chunks, list) and chunks:
                for i, ch in enumerate(chunks):
                    txt = (ch.get("text") if isinstance(ch, dict) else str(ch or "")).strip()
                    if txt:
                        page_map[str(start_page + i)] = txt
                if page_map:
                    return page_map
        except Exception:
            pass
    try:
        import pymupdf as fitz  # PyMuPDF cepat (~50ms/PDF) tanpa warning deprecation
        doc = fitz.open(file_path)
        for i, page in enumerate(doc):
            txt = re.sub(r"\s+", " ", page.get_text("text") or "").strip()
            if txt:
                page_map[str(start_page + i)] = txt
        doc.close()
        return page_map
    except Exception:
        pass
    try:
        from pypdf import PdfReader
        reader = PdfReader(file_path)
        for i, page in enumerate(reader.pages):
            txt = re.sub(r"\s+", " ", page.extract_text() or "").strip()
            if txt:
                page_map[str(start_page + i)] = txt
    except Exception:
        pass
    return page_map

def _extract_uploaded_file_text(file_path: str, ext: str, max_pages: int = 25) -> str:
    text_chunks: list[str] = []
    try:
        if ext == ".pdf":
            page_indices = None
            try:
                import pymupdf
                with pymupdf.open(file_path) as _d:
                    total_pg = len(_d)
                page_indices = list(range(min(max_pages, total_pg)))
            except Exception:
                page_indices = list(range(max_pages))
            try:
                import pymupdf4llm
                chunks = pymupdf4llm.to_markdown(file_path, pages=page_indices, page_chunks=True)
                if isinstance(chunks, list) and chunks:
                    for ch in chunks[:max_pages]:
                        t = (ch.get("text") if isinstance(ch, dict) else str(ch or "")).strip()
                        if t:
                            text_chunks.append(t)
            except Exception:
                pass
            if not text_chunks:
                try:
                    import pymupdf
                    with pymupdf.open(file_path) as doc:
                        for i in range(min(max_pages, len(doc))):
                            t = doc[i].get_text("text") or ""
                            if t.strip():
                                text_chunks.append(t.strip())
                except Exception:
                    try:
                        from pypdf import PdfReader
                        reader = PdfReader(file_path)
                        for page in reader.pages[:max_pages]:
                            t = page.extract_text() or ""
                            if t.strip():
                                text_chunks.append(t.strip())
                    except Exception:
                        pass
        elif ext == ".docx":
            import docx
            doc = docx.Document(file_path)
            for p in doc.paragraphs:
                if p.text.strip():
                    text_chunks.append(p.text.strip())
        elif ext in (".txt", ".md"):
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                text_chunks.append(f.read())
    except Exception as exc:
        print(f"[UserUpload Extract Warning] {exc}")
    full_text = "\n\n".join(text_chunks).strip()
    return full_text[:18000]


@router.post("/", response_model=SourceDTO)
def create_or_get_source(
    source_in: SourceDTO,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    _require_authenticated_if_enabled(current_user)
    authors_data = []
    for a in source_in.authors:
        if isinstance(a, dict):
            authors_data.append(a)
        else:
            authors_data.append({"given": getattr(a, "given", ""), "family": getattr(a, "family", "")})

    existing = None
    if source_in.doi:
        existing = db.query(Source).filter(Source.doi == source_in.doi).first()

    if not existing:
        existing = db.query(Source).filter(Source.title == source_in.title).first()

    if existing:
        return existing

    new_source = Source(
        doi=source_in.doi,
        title=source_in.title,
        authors=authors_data,
        year=source_in.year,
        type=source_in.type,
        venue=source_in.venue,
        volume=source_in.volume,
        issue=source_in.issue,
        pages=source_in.pages,
        publisher=source_in.publisher,
        city=source_in.city,
        url=source_in.url,
        oa_url=source_in.oa_url,
        abstract=source_in.abstract,
        language=source_in.language,
        cited_by_count=source_in.cited_by_count,
        origin_db=source_in.origin_db,
        external_id=source_in.external_id,
        flags=source_in.flags,
        raw=source_in.raw,
    )
    db.add(new_source)
    db.commit()
    db.refresh(new_source)
    return new_source


@router.post("/user-manual")
async def add_manual_user_source(
    payload: ManualUserSourceIn,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    proj = db.query(Project).filter(Project.id == payload.project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")
    assert_project_owner(proj, current_user)

    clean_title = (payload.title or "").strip()
    if not clean_title:
        raise HTTPException(status_code=400, detail="Judul sumber wajib diisi.")

    authors_list = _parse_authors_string(payload.authors_text)
    excerpt_clean = (payload.excerpt or "").strip()
    stype = (payload.source_type or "book").strip()
    clean_venue = (payload.venue or "").strip() or None
    clean_publisher = (payload.publisher or "").strip() or None
    if stype == "journal-article" and not clean_venue and clean_publisher:
        clean_venue = clean_publisher
    clean_doi = (payload.doi or "").strip() or None
    if clean_doi:
        clean_doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", clean_doi, flags=re.IGNORECASE).strip()

    raw_payload = {"excerpt": excerpt_clean, "user_provided": True}
    if payload.journal_category and payload.journal_category.strip():
        raw_payload["journal_category"] = payload.journal_category.strip()

    new_source = Source(
        doi=clean_doi,
        title=clean_title,
        authors=authors_list,
        year=payload.year,
        type=stype,
        venue=clean_venue,
        publisher=clean_publisher,
        volume=(payload.volume or "").strip() or None,
        issue=(payload.issue or "").strip() or None,
        city=(payload.city or "").strip() or None,
        pages=(payload.pages or "").strip() or None,
        url=(payload.url or "").strip() or None,
        abstract=excerpt_clean or f"Sumber referensi bawaan penulis: {clean_title}.",
        language=proj.language or "id",
        cited_by_count=0,
        origin_db="user_manual",
        external_id=f"user_manual_{uuid.uuid4().hex[:10]}",
        flags={"user_provided": True, "full_text_ready": bool(excerpt_clean)},
        raw=raw_payload,
    )
    db.add(new_source)
    db.commit()
    db.refresh(new_source)

    ps = ProjectSource(
        project_id=payload.project_id,
        source_id=new_source.id,
        state="selected",
        role="teori",
        relevance_score=1.0,
        llm_reason="Sumber bawaan penulis (input manual)",
        user_note=excerpt_clean[:1000] if excerpt_clean else None,
    )
    db.add(ps)
    db.commit()
    active_cm, synced_ok = await _auto_push_to_citation_manager(
        new_source, project_obj=proj, current_user=current_user, db=db
    )

    return {
        "status": "success",
        "citation_manager": active_cm,
        "zotero_synced": synced_ok if active_cm == "zotero" else False,
        "mendeley_synced": synced_ok if active_cm == "mendeley" else False,
        "source": {
            "id": new_source.id,
            "title": new_source.title,
            "authors": new_source.authors,
            "year": new_source.year,
            "type": new_source.type,
            "origin_db": new_source.origin_db,
            "url": new_source.url,
            "user_provided": True,
        },
    }


@router.post("/user-upload")
async def upload_user_source(
    project_id: int = Form(...),
    title: str = Form(""),
    authors_text: str = Form(""),
    year: Optional[int] = Form(None),
    source_type: str = Form("journal-article"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    proj = db.query(Project).filter(Project.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")
    assert_project_owner(proj, current_user)

    orig_filename = file.filename or "dokumen_user.pdf"
    ext = os.path.splitext(orig_filename)[1].lower()
    if ext not in (".pdf", ".docx", ".txt", ".md"):
        raise HTTPException(status_code=400, detail="Format file harus PDF, DOCX, atau TXT.")

    content_bytes = await file.read()
    max_bytes = max(1, int(getattr(settings, "max_upload_mb", 15) or 15)) * 1024 * 1024
    if len(content_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Ukuran file melebihi batas maksimum {settings.max_upload_mb} MB.")

    pdf_dir = os.path.join("backend", "data", "pdfs")
    os.makedirs(pdf_dir, exist_ok=True)
    safe_name = f"user_{project_id}_{uuid.uuid4().hex[:8]}{ext}"
    saved_path = os.path.join(pdf_dir, safe_name)

    with open(saved_path, "wb") as out_f:
        out_f.write(content_bytes)

    extracted_text = await asyncio.to_thread(_extract_uploaded_file_text, saved_path, ext, 25)
    page_texts_map = await asyncio.to_thread(_extract_pdf_page_map, saved_path, 1) if ext == ".pdf" else {}
    inferred_title = (title or "").strip() or os.path.splitext(orig_filename)[0].replace("_", " ").replace("-", " ").strip()
    authors_list = _parse_authors_string(authors_text)
    labeled_abs = (
        "\n".join(f"[Halaman {k}] {v[:650]}" for k, v in list(page_texts_map.items())[:8])[:6000]
        if page_texts_map
        else (extracted_text[:4500] if extracted_text else f"Dokumen unggahan penulis: {orig_filename}")
    )

    new_source = Source(
        doi=None,
        title=inferred_title,
        authors=authors_list,
        year=year,
        type=source_type or "journal-article",
        abstract=labeled_abs,
        language=proj.language or "id",
        cited_by_count=0,
        origin_db="user_upload",
        external_id=safe_name,
        flags={"user_provided": True, "local_file": saved_path, "full_text_ready": bool(extracted_text)},
        raw={
            "filename": orig_filename,
            "saved_path": saved_path,
            "extracted_text": extracted_text,
            "page_texts": page_texts_map,
            "user_provided": True,
        },
    )
    db.add(new_source)
    db.commit()
    db.refresh(new_source)

    ps = ProjectSource(
        project_id=project_id,
        source_id=new_source.id,
        state="selected",
        role="teori",
        relevance_score=1.0,
        llm_reason=f"Dokumen unggahan penulis ({orig_filename})",
        user_note=extracted_text[:1500] if extracted_text else None,
    )
    db.add(ps)
    db.commit()
    active_cm, synced_ok = await _auto_push_to_citation_manager(
        new_source, project_obj=proj, current_user=current_user, db=db
    )

    return {
        "status": "success",
        "citation_manager": active_cm,
        "zotero_synced": synced_ok if active_cm == "zotero" else False,
        "mendeley_synced": synced_ok if active_cm == "mendeley" else False,
        "extracted_chars": len(extracted_text),
        "source": {
            "id": new_source.id,
            "title": new_source.title,
            "authors": new_source.authors,
            "year": new_source.year,
            "type": new_source.type,
            "origin_db": new_source.origin_db,
            "user_provided": True,
        },
    }


import json
import httpx

def _parse_ojs_and_meta_tags(html: str, url: str = "") -> dict:
    """Ekstrak langsung meta-tag standar OJS / Dublin Core / OpenGraph dari HTML tanpa bergantung pada LLM."""
    if not html:
        return {}

    def get_all_meta(names: list[str]) -> list[str]:
        vals = []
        for nm in names:
            pat1 = rf'<meta[^>]+(?:name|property)=["\']{re.escape(nm)}["\'][^>]+content=["\']([^"\']+)["\']'
            pat2 = rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:name|property)=["\']{re.escape(nm)}["\']'
            for m in re.finditer(pat1, html, flags=re.IGNORECASE):
                v = re.sub(r"\s+", " ", m.group(1)).strip()
                if v and v not in vals:
                    vals.append(v)
            for m in re.finditer(pat2, html, flags=re.IGNORECASE):
                v = re.sub(r"\s+", " ", m.group(1)).strip()
                if v and v not in vals:
                    vals.append(v)
        return vals

    titles = get_all_meta(["citation_title", "DC.Title", "og:title"])
    authors = get_all_meta(["citation_author", "DC.Creator.PersonalName", "author"])
    dates = get_all_meta(["citation_date", "citation_publication_date", "DC.Date.issued", "DC.Date.created"])
    venues = get_all_meta(["citation_journal_title", "DC.Source"])
    publishers = get_all_meta(["citation_publisher", "DC.Publisher"])
    dois = get_all_meta(["citation_doi", "DC.Identifier.DOI"])
    volumes = get_all_meta(["citation_volume", "DC.Source.Volume"])
    issues = get_all_meta(["citation_issue", "DC.Source.Issue"])
    fp = get_all_meta(["citation_firstpage"])
    lp = get_all_meta(["citation_lastpage"])
    descs = get_all_meta(["DC.Description", "description", "og:description"])
    issn = get_all_meta(["citation_issn"])

    title_val = titles[0] if titles else ""
    if not title_val:
        m_t = re.search(r"<title[^>]*>(.*?)</title>", html, flags=re.IGNORECASE | re.DOTALL)
        if m_t:
            title_val = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m_t.group(1))).split("|")[0].strip()

    year_val = None
    for d in dates:
        m_y = re.search(r"(19\d{2}|20\d{2})", d)
        if m_y:
            year_val = int(m_y.group(1))
            break

    pages_val = ""
    if fp and lp:
        pages_val = f"{fp[0]}-{lp[0]}" if fp[0] != lp[0] else fp[0]
    elif fp:
        pages_val = fp[0]

    url_low = (url or "").lower()
    title_low = (title_val or "").lower()
    is_statute_hint = (
        any(k in url_low for k in ("peraturan.bpk.go.id", "peraturan.go.id", "jdih.", "/jdih/", "ojk.go.id", "dsnmui"))
        or bool(re.search(r"\b(undang-undang|uu\s+no|peraturan\s+(pemerintah|presiden|menteri|ojk|otoritas|bank\s+indonesia|mahkamah|komisi)|pojk|pbi|perpres|permen|psak\s+\d+|fatwa\s+dsn)\b", title_low))
    )
    is_journal_hint = bool(venues or issn or fp or dois or volumes)

    if is_statute_hint and not is_journal_hint:
        src_type = "statute"
    elif is_journal_hint:
        src_type = "journal-article"
    else:
        # Biarkan 9Router menentukan jenis sumber (book / journal-article / statute) dari isi halaman
        src_type = ""

    return {
        "title": title_val,
        "authors_text": "; ".join(authors),
        "year": year_val,
        "source_type": src_type,
        "venue": venues[0] if venues else "",
        "publisher": publishers[0] if publishers else (venues[0] if venues else ""),
        "volume": volumes[0] if volumes else "",
        "issue": issues[0] if issues else "",
        "doi": re.sub(r"^https?://(?:dx\.)?doi\.org/", "", dois[0], flags=re.IGNORECASE).strip() if dois else "",
        "pages": pages_val,
        "excerpt": descs[0] if descs else "",
    }


async def _fetch_url_package(url: str) -> tuple[str, dict]:
    """Ambil HTML/PDF dari URL menggunakan curl_cffi (Chrome impersonate) + fallback httpx, serta ekstrak meta-tag OJS."""
    clean_url = (url or "").strip()
    if not clean_url:
        return "", {}
    if clean_url.startswith("10."):
        clean_url = f"https://doi.org/{clean_url}"

    content_bytes = b""
    html_text = ""
    ctype = ""

    # 1. Coba curl_cffi (menembus proteksi bot OJS Indonesia seperti jurnal.ardenjaya.com)
    try:
        from curl_cffi import requests as cffi_req
        res = cffi_req.get(clean_url, impersonate="chrome", timeout=25, allow_redirects=True)
        if res.status_code == 200:
            content_bytes = res.content or b""
            ctype = (res.headers.get("content-type") or "").lower()
            if "application/pdf" not in ctype and content_bytes[:5] != b"%PDF-":
                html_text = res.text or content_bytes.decode("utf-8", errors="ignore")
    except Exception as exc:
        print(f"[curl_cffi URL Warning] {exc}")

    # 2. Fallback httpx jika curl_cffi belum berhasil
    if not content_bytes and not html_text:
        try:
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0 Safari/537.36"}
            async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
                res = await client.get(clean_url, headers=headers)
                if res.status_code == 200:
                    content_bytes = res.content or b""
                    ctype = (res.headers.get("content-type") or "").lower()
                    if "application/pdf" not in ctype and content_bytes[:5] != b"%PDF-":
                        html_text = res.text or ""
        except Exception as exc:
            print(f"[httpx URL Warning] {exc}")

    # Jika URL mengarah langsung ke file PDF
    if "application/pdf" in ctype or content_bytes[:5] == b"%PDF-":
        tmp_path = os.path.join("backend", "data", "pdfs", f"tmp_url_{uuid.uuid4().hex[:8]}.pdf")
        os.makedirs(os.path.dirname(tmp_path), exist_ok=True)
        with open(tmp_path, "wb") as f:
            f.write(content_bytes)
        txt = _extract_uploaded_file_text(tmp_path, ".pdf")
        try:
            os.remove(tmp_path)
        except Exception:
            pass
        return txt, {}

    meta_dict = _parse_ojs_and_meta_tags(html_text, url=clean_url)
    body_clean = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html_text, flags=re.DOTALL | re.IGNORECASE)
    body_clean = re.sub(r"<[^>]+>", " ", body_clean)
    body_clean = re.sub(r"\s+", " ", body_clean).strip()

    meta_summary = "\n".join(f"{k}: {v}" for k, v in meta_dict.items() if v)
    combined_text = (meta_summary + "\n\n" + body_clean[:5000]).strip()
    return combined_text, meta_dict


async def _call_9router_extract(raw_text: str, hint_url: str = "", pre_meta: Optional[dict] = None) -> dict:
    """Gunakan LLMClient(purpose='search') melalui 9Router untuk mengekstrak & melengkapi metadata sumber."""
    from backend.app.llm.client import LLMClient

    base_meta = dict(pre_meta or {})
    prompt = (
        "Ekstrak dan rapikan metadata bibliografi akademik dari teks berikut menjadi JSON valid murni (tanpa markdown).\n"
        "Format JSON:\n"
        "{\n"
        '  "title": "Judul lengkap karya",\n'
        '  "authors_text": "Nama penulis dipisah titik koma (;), contoh: Ahmad Fauzi; Siti Aminah",\n'
        '  "year": 2024,\n'
        '  "source_type": "journal-article atau book atau statute",\n'
        '  "venue": "Nama jurnal (khusus jika journal-article)",\n'
        '  "publisher": "Nama penerbit atau lembaga",\n'
        '  "volume": "Nomor volume jurnal (jika ada)",\n'
        '  "issue": "Nomor terbitan/issue jurnal (jika ada)",\n'
        '  "city": "Kota terbit buku (jika book)",\n'
        '  "doi": "DOI artikel (jika ada, misal 10.1234/abcd)",\n'
        '  "pages": "Rentang halaman, contoh: 112-125",\n'
        '  "excerpt": "Ringkasan padat 2-3 kalimat isi utama sumber dalam bahasa Indonesia"\n'
        "}\n\n"
        f"URL: {hint_url}\n"
        f"Teks:\n{raw_text[:6000]}"
    )

    sys_extract_prompt = "Anda adalah ekstraktor metadata bibliografi akademik presisi. Keluarkan HANYA objek JSON valid tanpa markdown maupun komentar tambahan."
    model_label = "ojs-meta-parser"
    try:
        llm = LLMClient(purpose="search")
        resp_text = await asyncio.wait_for(
            llm.generate_completion(sys_extract_prompt, prompt),
            timeout=45.0,
        )
        if resp_text and not str(resp_text).strip().startswith("[KESALAHAN"):
            clean_resp = re.sub(r"^```(?:json)?|```$", "", str(resp_text).strip(), flags=re.MULTILINE).strip()
            m_json = re.search(r"\{.*\}", clean_resp, flags=re.DOTALL)
            if m_json:
                llm_data = json.loads(m_json.group(0))
                # Gabungkan: meta-tag OJS presisi menjadi prioritas untuk judul/penulis/tahun/halaman, 9Router melengkapi yang kosong & ringkasan
                for k in ("title", "authors_text", "venue", "publisher", "volume", "issue", "city", "doi", "pages", "excerpt"):
                    if not base_meta.get(k) and llm_data.get(k):
                        base_meta[k] = str(llm_data[k]).strip()
                raw_yr = llm_data.get("year")
                if not base_meta.get("year") and raw_yr is not None:
                    m_y = re.search(r"(19\d{2}|20\d{2})", str(raw_yr))
                    if m_y:
                        base_meta["year"] = int(m_y.group(1))
                if not base_meta.get("source_type") and llm_data.get("source_type") in ("book", "journal-article", "statute"):
                    base_meta["source_type"] = llm_data["source_type"]
                model_label = f"9router:{llm.model or 'search'}"
    except Exception as exc:
        print(f"[9Router Extract Warning] {exc}")

    base_meta["_model_used"] = model_label
    return base_meta


# Alias backward compatibility
_call_qwen_ollama_extract = _call_9router_extract


@router.post("/auto-extract")
async def auto_extract_user_source(
    url: str = Form(""),
    file: Optional[UploadFile] = File(None),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    _require_authenticated_if_enabled(current_user)
    raw_text = ""
    pre_meta: dict = {}
    hint_url = (url or "").strip()

    if file is not None and file.filename:
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in (".pdf", ".docx", ".txt", ".md"):
            raise HTTPException(status_code=400, detail="Format file harus PDF, DOCX, atau TXT.")
        file_bytes = await file.read()
        max_bytes = max(1, int(getattr(settings, "max_upload_mb", 15) or 15)) * 1024 * 1024
        if len(file_bytes) > max_bytes:
            raise HTTPException(status_code=413, detail=f"Ukuran file melebihi batas maksimum {settings.max_upload_mb} MB.")
        tmp_dir = os.path.join("backend", "data", "pdfs")
        os.makedirs(tmp_dir, exist_ok=True)
        tmp_path = os.path.join(tmp_dir, f"tmp_extract_{uuid.uuid4().hex[:8]}{ext}")
        with open(tmp_path, "wb") as f:
            f.write(file_bytes)
        raw_text = await asyncio.to_thread(_extract_uploaded_file_text, tmp_path, ext, 6)
        # Fallback metadata bawaan properti PDF bila LLM belum melengkapi
        if ext == ".pdf":
            try:
                import pymupdf
                with pymupdf.open(tmp_path) as _d:
                    pdf_meta = _d.metadata or {}
                    if pdf_meta.get("title") and len(str(pdf_meta["title"]).strip()) > 6:
                        pre_meta.setdefault("title", str(pdf_meta["title"]).strip())
                    if pdf_meta.get("author") and len(str(pdf_meta["author"]).strip()) > 2:
                        pre_meta.setdefault("authors_text", str(pdf_meta["author"]).strip())
            except Exception:
                pass
        try:
            os.remove(tmp_path)
        except Exception:
            pass
    elif hint_url:
        safe_url = validate_safe_public_url(hint_url)
        raw_text, pre_meta = await _fetch_url_package(safe_url)
    else:
        raise HTTPException(status_code=400, detail="Pilih file atau masukkan URL terlebih dahulu.")

    if not raw_text.strip() and not pre_meta.get("title"):
        return {"status": "empty", "detail": "Halaman atau file tidak dapat dibaca (terproteksi atau kosong)."}

    extracted = await _call_9router_extract(raw_text, hint_url=hint_url, pre_meta=pre_meta)
    return {
        "status": "success",
        "model_used": extracted.get("_model_used", "llm"),
        "metadata": {
            "title": str(extracted.get("title") or "").strip(),
            "authors_text": str(extracted.get("authors_text") or "").strip(),
            "year": extracted.get("year") if isinstance(extracted.get("year"), int) else None,
            "source_type": extracted.get("source_type") if extracted.get("source_type") in ("book", "journal-article", "statute") else "journal-article",
            "venue": str(extracted.get("venue") or "").strip(),
            "publisher": str(extracted.get("publisher") or "").strip(),
            "volume": str(extracted.get("volume") or "").strip(),
            "issue": str(extracted.get("issue") or "").strip(),
            "city": str(extracted.get("city") or "").strip(),
            "doi": str(extracted.get("doi") or "").strip(),
            "pages": str(extracted.get("pages") or "").strip(),
            "excerpt": str(extracted.get("excerpt") or "").strip(),
        },
    }


# ==============================================================================
# Edit Metadata Sumber Referensi (GET & PATCH /api/sources/{source_id})
# ==============================================================================
class SourceMetadataUpdateIn(BaseModel):
    title: Optional[str] = None
    authors_text: Optional[str] = None
    year: Optional[int] = None
    source_type: Optional[str] = None
    venue: Optional[str] = None
    publisher: Optional[str] = None
    volume: Optional[str] = None
    issue: Optional[str] = None
    pages: Optional[str] = None
    city: Optional[str] = None
    doi: Optional[str] = None
    url: Optional[str] = None


def _format_authors_to_text(authors_list) -> str:
    if not isinstance(authors_list, list):
        return ""
    parts = []
    for a in authors_list:
        if isinstance(a, dict):
            full = f"{a.get('given', '')} {a.get('family', '')}".strip()
            if full:
                parts.append(full)
        elif str(a).strip():
            parts.append(str(a).strip())
    return "; ".join(parts)


@router.get("/{source_id}")
def get_source_detail(
    source_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    _require_authenticated_if_enabled(current_user)
    src = db.query(Source).filter(Source.id == source_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Sumber tidak ditemukan")

    if current_user is not None and (current_user.role or "").lower() != "admin":
        from backend.app.models import Project, ProjectSource
        owns_link = (
            db.query(ProjectSource.source_id)
            .join(Project, Project.id == ProjectSource.project_id)
            .filter(
                ProjectSource.source_id == source_id,
                Project.user_id == current_user.user_id,
            )
            .first()
        )
        if not owns_link:
            raise HTTPException(
                status_code=403,
                detail="Anda tidak memiliki akses untuk mengubah metadata sumber ini.",
            )
    return {
        "id": src.id,
        "title": src.title or "",
        "authors": src.authors or [],
        "authors_text": _format_authors_to_text(src.authors),
        "year": src.year,
        "type": src.type or "journal-article",
        "venue": src.venue or "",
        "publisher": src.publisher or "",
        "volume": src.volume or "",
        "issue": src.issue or "",
        "pages": src.pages or "",
        "city": src.city or "",
        "doi": src.doi or "",
        "url": src.url or src.oa_url or "",
    }


@router.patch("/{source_id}")
def update_source_metadata(
    source_id: int,
    payload: SourceMetadataUpdateIn,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    _require_authenticated_if_enabled(current_user)
    src = db.query(Source).filter(Source.id == source_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Sumber tidak ditemukan")

    if current_user is not None and (current_user.role or "").lower() != "admin":
        from backend.app.models import Project, ProjectSource
        owns_link = (
            db.query(ProjectSource.source_id)
            .join(Project, Project.id == ProjectSource.project_id)
            .filter(
                ProjectSource.source_id == source_id,
                Project.user_id == current_user.user_id,
            )
            .first()
        )
        if not owns_link:
            raise HTTPException(
                status_code=403,
                detail="Anda tidak memiliki akses untuk mengubah metadata sumber ini.",
            )

    if payload.title is not None and payload.title.strip():
        src.title = payload.title.strip()
    if payload.authors_text is not None:
        src.authors = _parse_authors_string(payload.authors_text)
    if payload.year is not None:
        src.year = payload.year
    if payload.source_type is not None and payload.source_type.strip():
        src.type = payload.source_type.strip()

    for fld in ("venue", "publisher", "volume", "issue", "pages", "city", "doi", "url"):
        val = getattr(payload, fld, None)
        if val is not None:
            clean_val = val.strip() or None
            if fld == "doi" and clean_val:
                dup = db.query(Source.id).filter(Source.doi == clean_val, Source.id != src.id).first()
                if dup:
                    raise HTTPException(status_code=409, detail="DOI tersebut sudah digunakan oleh sumber lain di database.")
            setattr(src, fld, clean_val)

    db.commit()
    db.refresh(src)
    return {
        "id": src.id,
        "title": src.title or "",
        "authors": src.authors or [],
        "authors_text": _format_authors_to_text(src.authors),
        "year": src.year,
        "type": src.type or "journal-article",
        "venue": src.venue or "",
        "publisher": src.publisher or "",
        "volume": src.volume or "",
        "issue": src.issue or "",
        "pages": src.pages or "",
        "city": src.city or "",
        "doi": src.doi or "",
        "url": src.url or src.oa_url or "",
    }
