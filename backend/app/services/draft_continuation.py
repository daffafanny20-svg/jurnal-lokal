import io
import re
import zipfile
from typing import Any, Dict, List
from docx import Document


_CANONICAL_CHAPTERS: Dict[str, List[Dict[str, Any]]] = {
    "makalah": [
        {
            "title": "BAB I PENDAHULUAN",
            "patterns": [r"^\s*BAB\s+(?:I|1)(?:\s+|$|(?=PENDAHULUAN))", r"^\s*(?:I\.|1\.)?\s*PENDAHULUAN\b"],
            "guidance": "Latar Belakang, Rumusan Masalah, dan Tujuan Penulisan.",
            "target_words": 800,
        },
        {
            "title": "BAB II PEMBAHASAN",
            "patterns": [r"^\s*BAB\s+(?:II|2)(?:\s+|$|(?=PEMBAHASAN))", r"^\s*(?:II\.|2\.)?\s*PEMBAHASAN\b"],
            "guidance": "Pembahasan mendalam menjawab setiap Rumusan Masalah secara sistematis.",
            "target_words": 2000,
        },
        {
            "title": "BAB III PENUTUP",
            "patterns": [r"^\s*BAB\s+(?:III|3)(?:\s+|$|(?=PENUTUP|KESIMPULAN))", r"^\s*(?:III\.|3\.)?\s*PENUTUP\b"],
            "guidance": "Simpulan langsung menjawab Rumusan Masalah dan Saran konstruktif.",
            "target_words": 400,
        },
    ],
    "skripsi": [
        {
            "title": "BAB I PENDAHULUAN",
            "patterns": [r"^\s*BAB\s+(?:I|1)(?:\s+|$|(?=PENDAHULUAN))", r"^\s*PENDAHULUAN\b"],
            "guidance": "Latar Belakang, Rumusan Masalah, Tujuan, Manfaat, dan Sistematika.",
            "target_words": 1500,
        },
        {
            "title": "BAB II KAJIAN PUSTAKA",
            "patterns": [r"^\s*BAB\s+(?:II|2)(?:\s+|$|(?=KAJIAN|TINJAUAN|LANDASAN))", r"^\s*(?:KAJIAN\s+PUSTAKA|TINJAUAN\s+PUSTAKA|LANDASAN\s+TEORI)\b"],
            "guidance": "Landasan teori, penelitian terdahulu, dan kerangka berpikir.",
            "target_words": 2500,
        },
        {
            "title": "BAB III METODE PENELITIAN",
            "patterns": [r"^\s*BAB\s+(?:III|3)(?:\s+|$|(?=METODE|METODOLOGI))", r"^\s*(?:METODE\s+PENELITIAN|METODOLOGI\s+PENELITIAN)\b"],
            "guidance": "Jenis penelitian, sumber data, teknik pengumpulan, dan analisis data.",
            "target_words": 1200,
        },
        {
            "title": "BAB IV HASIL DAN PEMBAHASAN",
            "patterns": [r"^\s*BAB\s+(?:IV|4)(?:\s+|$|(?=HASIL|PEMBAHASAN))", r"^\s*(?:HASIL\s+(?:PENELITIAN\s+)?DAN\s+PEMBAHASAN)\b"],
            "guidance": "Paparan hasil temuan, analisis data/statistik, dan pembahasan teoretis.",
            "target_words": 3000,
        },
        {
            "title": "BAB V PENUTUP",
            "patterns": [r"^\s*BAB\s+(?:V|5)(?:\s+|$|(?=PENUTUP|KESIMPULAN))", r"^\s*(?:PENUTUP|KESIMPULAN\s+DAN\s+SARAN)\b"],
            "guidance": "Simpulan menjawab Rumusan Masalah dan Saran.",
            "target_words": 500,
        },
    ],
    "jurnal": [
        {
            "title": "ABSTRAK",
            "patterns": [r"^\s*ABSTRAK\b"],
            "guidance": "Abstrak Bahasa Indonesia dan Abstract Bahasa Inggris + Kata Kunci.",
            "target_words": 300,
        },
        {
            "title": "PENDAHULUAN",
            "patterns": [r"^\s*(?:I\.|1\.)?\s*PENDAHULUAN\b"],
            "guidance": "Latar belakang, research gap, dan rumusan masalah.",
            "target_words": 800,
        },
        {
            "title": "METODE",
            "patterns": [r"^\s*(?:II\.|2\.)?\s*METODE(?:\s+PENELITIAN)?\b"],
            "guidance": "Desain riset, sumber data, dan teknik analisis.",
            "target_words": 600,
        },
        {
            "title": "HASIL DAN PEMBAHASAN",
            "patterns": [r"^\s*(?:III\.|3\.)?\s*HASIL\s+DAN\s+PEMBAHASAN\b"],
            "guidance": "Analisis temuan data, tabel/grafik, dan pembahasan.",
            "target_words": 1600,
        },
        {
            "title": "SIMPULAN",
            "patterns": [r"^\s*(?:IV\.|4\.)?\s*(?:SIMPULAN|KESIMPULAN)\b"],
            "guidance": "Ringkasan temuan utama dan implikasi penelitian.",
            "target_words": 350,
        },
    ],
}


def _extract_paragraphs(file_bytes: bytes, ext: str) -> List[str]:
    if ext == ".docx":
        doc = Document(io.BytesIO(file_bytes))
        return [re.sub(r"[\r\n]+", " ", p.text).strip() for p in doc.paragraphs if p.text and p.text.strip()]
    if ext == ".pdf":
        import pymupdf
        out: List[str] = []
        with pymupdf.open(stream=file_bytes, filetype="pdf") as pdf:
            for page in pdf:
                for ln in (page.get_text("text") or "").splitlines():
                    s = ln.strip()
                    if s:
                        out.append(s)
        return out
    return [ln.strip() for ln in file_bytes.decode("utf-8", errors="ignore").splitlines() if ln.strip()]


def _is_toc_line(text: str) -> bool:
    """Deteksi baris Daftar Isi (diakhiri tab/titik-titik + nomor halaman atau romawi kecil)."""
    s = (text or "").strip()
    if not s or len(s) > 130:
        return False
    if re.search(r"(?:\t|\.{3,}|\s{2,})(?:\d{1,4}|[ivx]{1,5})\s*$", s, re.IGNORECASE):
        return True
    if re.match(r"^(?:KATA\s+PENGANTAR|DAFTAR\s+ISI|DAFTAR\s+PUSTAKA|BAB\s+[IVX0-9]+|[A-E]\.\s+.+?)\s+\d{1,3}\s*$", s, re.IGNORECASE):
        return True
    return False


def parse_existing_draft(file_bytes: bytes, ext: str, doc_type: str) -> Dict[str, Any]:
    """Deteksi otomatis bab mana yang sudah ditulis user dan bab mana yang belum ditulis (mengabaikan Daftar Isi)."""
    dt = (doc_type or "makalah").strip().lower()
    specs = _CANONICAL_CHAPTERS.get(dt, _CANONICAL_CHAPTERS["makalah"])
    paragraphs = _extract_paragraphs(file_bytes, ext)

    # Deteksi judul dari baris awal sebelum bab pertama / Daftar Isi
    detected_title = ""
    skip_title_kw = ("makalah", "skripsi", "diajukan", "oleh", "nim", "fakultas", "program studi", "universitas", "daftar isi", "kata pengantar")
    for p in paragraphs[:18]:
        low = p.lower()
        if any(re.match(pat, p, re.IGNORECASE) for sp in specs for pat in sp["patterns"]):
            break
        if len(p.split()) >= 4 and len(p) <= 220 and not any(k in low for k in skip_title_kw):
            detected_title = p
            break

    # Petakan setiap paragraf ke indeks bab kanonik (abaikan blok DAFTAR ISI & baris TOC)
    buckets: Dict[int, List[str]] = {idx: [] for idx in range(len(specs))}
    cur_idx: int = -1
    in_toc: bool = False
    for p in paragraphs:
        if _is_toc_line(p):
            continue
        if re.match(r"^\s*DAFTAR\s+ISI\b", p, re.IGNORECASE):
            in_toc = True
            cur_idx = -1
            continue
        if re.match(r"^\s*DAFTAR\s+PUSTAKA\b", p, re.IGNORECASE):
            in_toc = False
            cur_idx = -2
            continue
        matched_idx = None
        if len(p) <= 110:
            for idx, sp in enumerate(specs):
                if any(re.match(pat, p, re.IGNORECASE) for pat in sp["patterns"]):
                    matched_idx = idx
                    break
        if matched_idx is not None:
            in_toc = False
            cur_idx = matched_idx
            continue
        if in_toc:
            continue
        if cur_idx >= 0:
            buckets[cur_idx].append(p)

    # Ekstrak Rumusan Masalah dari BAB I jika ada
    detected_rqs: List[str] = []
    in_rq = False
    for p in buckets.get(0, []):
        if re.match(r"^\s*(?:[A-E]\.\s*)?Rumusan\s+Masalah\b", p, re.IGNORECASE):
            in_rq = True
            continue
        if in_rq and re.match(r"^\s*(?:[A-E]\.\s*)?(?:Tujuan|Manfaat|Kajian|Metode)\b", p, re.IGNORECASE):
            break
        if in_rq and "?" in p:
            clean_q = re.sub(r"^\s*\d+[\.\)]\s*", "", p).strip()
            if len(clean_q) >= 12 and clean_q not in detected_rqs:
                detected_rqs.append(clean_q)
                if len(detected_rqs) >= 5:
                    break

    chapters: List[Dict[str, Any]] = []
    completed_titles: List[str] = []
    pending_titles: List[str] = []

    for idx, sp in enumerate(specs):
        body_text = "\n\n".join(buckets[idx]).strip()
        word_count = len(body_text.split()) if body_text else 0
        has_real_prose = any(len(para.split()) >= 15 for para in buckets[idx])
        is_done = word_count >= 25 and has_real_prose
        if is_done:
            completed_titles.append(sp["title"])
        else:
            pending_titles.append(sp["title"])
        chapters.append({
            "title": sp["title"],
            "guidance": sp["guidance"],
            "target_words": sp["target_words"],
            "content_md": body_text,
            "word_count": word_count,
            "status": "done" if is_done else "pending",
            "locked": is_done,
            "is_user_original": is_done,
        })

    return {
        "detected_title": detected_title or "Naskah Lanjutan",
        "chapters": chapters,
        "completed_titles": completed_titles,
        "pending_titles": pending_titles,
        "detected_research_questions": detected_rqs,
    }


def extract_style_profile_from_docx(file_bytes: bytes) -> Dict[str, Any]:
    """Ekstrak margin, ukuran kertas, font dominan, spasi, gaya sitasi, dan struktur heading dari contoh .docx."""
    doc = Document(io.BytesIO(file_bytes))
    sec = doc.sections[0] if doc.sections else None

    def _cm(val) -> float:
        return round(val.cm, 2) if val is not None else 3.0

    page_w = _cm(sec.page_width) if sec else 21.0
    page_h = _cm(sec.page_height) if sec else 29.7
    margins = {
        "top_cm": _cm(sec.top_margin) if sec else 3.0,
        "bottom_cm": _cm(sec.bottom_margin) if sec else 3.0,
        "left_cm": _cm(sec.left_margin) if sec else 4.0,
        "right_cm": _cm(sec.right_margin) if sec else 3.0,
    }

    font_counts: Dict[str, int] = {}
    size_counts: Dict[float, int] = {}
    spacings: List[float] = []
    headings: List[str] = []
    body_sample_parts: List[str] = []

    for p in doc.paragraphs:
        txt = (p.text or "").strip()
        if not txt:
            continue
        st_name = (p.style.name if p.style else "") or ""
        if "Heading" in st_name or (len(txt) <= 85 and (txt.isupper() or re.match(r"^(?:BAB\s+[IVX0-9]+|[A-E]\.|[0-9]+\.)\s+", txt))):
            if len(headings) < 25:
                headings.append(txt)
        else:
            if len(body_sample_parts) < 30:
                body_sample_parts.append(txt)

        ls = p.paragraph_format.line_spacing
        if isinstance(ls, (int, float)) and 0.9 <= float(ls) <= 3.0:
            spacings.append(round(float(ls), 2))

        for r in p.runs:
            if r.font and r.font.name:
                font_counts[r.font.name] = font_counts.get(r.font.name, 0) + len(r.text or "")
            if r.font and r.font.size:
                pt_val = round(r.font.size.pt, 1)
                size_counts[pt_val] = size_counts.get(pt_val, 0) + len(r.text or "")

    dom_font = max(font_counts.items(), key=lambda kv: kv[1])[0] if font_counts else "Times New Roman"
    dom_size = max(size_counts.items(), key=lambda kv: kv[1])[0] if size_counts else 12.0
    dom_spacing = max(set(spacings), key=spacings.count) if spacings else 1.5

    has_footnotes = False
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as z:
            if "word/footnotes.xml" in z.namelist():
                fn_xml = z.read("word/footnotes.xml").decode("utf-8", errors="ignore")
                has_footnotes = bool(re.search(r'w:id="[1-9]\d*"', fn_xml))
    except Exception:
        pass

    sample_blob = "\n".join(body_sample_parts)
    has_bodynote = bool(re.search(r"\([A-Z][a-zA-Z\-]+,\s*(?:19|20)\d{2}\)", sample_blob))
    citation_style = "footnote" if has_footnotes else ("bodynote" if has_bodynote else "footnote")

    return {
        "page_width_cm": page_w,
        "page_height_cm": page_h,
        **margins,
        "font_name": dom_font,
        "font_size_pt": dom_size,
        "line_spacing": dom_spacing,
        "citation_style": citation_style,
        "headings": headings,
        "summary": (
            f"Kertas {page_w}x{page_h} cm | Margin A:{margins['top_cm']} Kiri:{margins['left_cm']} B:{margins['bottom_cm']} Kanan:{margins['right_cm']} cm | "
            f"Font {dom_font} {dom_size}pt · Spasi {dom_spacing} · Sitasi {citation_style.upper()}"
        ),
    }



def _extract_docx_format_sample(file_bytes: bytes, max_chars: int = 28000) -> tuple[str, int]:
    doc = Document(io.BytesIO(file_bytes))
    non_empty = [p.text.strip() for p in doc.paragraphs if (p.text or "").strip()]
    total_chars = sum(len(t) for t in non_empty)

    heading_lines = []
    for p in doc.paragraphs:
        txt = (p.text or "").strip()
        if not txt:
            continue
        style_name = (getattr(getattr(p, "style", None), "name", "") or "").lower()
        is_head = (
            "heading" in style_name
            or "title" in style_name
            or bool(re.match(r"^(?:BAB\s+[IVX0-9]+|[A-Z]\.|[0-9]+\.[0-9]+|ABSTRAK|ABSTRACT|DAFTAR PUSTAKA)\b", txt, re.IGNORECASE))
        )
        if is_head and len(heading_lines) < 60:
            heading_lines.append(txt[:200])

    n = len(non_empty)
    head_sample = non_empty[:30]
    mid_start = max(0, (n // 2) - 7)
    mid_sample = non_empty[mid_start : mid_start + 15] if n > 45 else []
    tail_sample = non_empty[-15:] if n > 30 else []

    table_headers = []
    for tbl in doc.tables[:5]:
        if tbl.rows:
            cells = [c.text.strip().replace("\n", " ")[:40] for c in tbl.rows[0].cells if (c.text or "").strip()]
            if cells:
                table_headers.append(" | ".join(cells))

    has_footnotes = False
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as z:
            if "word/footnotes.xml" in z.namelist():
                fn_xml = z.read("word/footnotes.xml").decode("utf-8", errors="ignore")
                has_footnotes = bool(re.search(r'w:id="[1-9]\d*"', fn_xml))
    except Exception:
        pass

    parts = [
        f"[INFO DOKUMEN] total_paragraf={n}, total_karakter={total_chars}, footnotes_xml={has_footnotes}",
        "[STRUKTUR HEADING TERDETEKSI]\n" + ("\n".join(heading_lines) if heading_lines else "(Tidak ada heading eksplisit)"),
        "[SAMPEL AWAL DOKUMEN]\n" + "\n".join(head_sample),
    ]
    if mid_sample:
        parts.append("[SAMPEL TENGAH DOKUMEN]\n" + "\n".join(mid_sample))
    if tail_sample:
        parts.append("[SAMPEL AKHIR DOKUMEN]\n" + "\n".join(tail_sample))
    if table_headers:
        parts.append("[SAMPEL HEADER TABEL]\n" + "\n".join(table_headers))

    combined = "\n\n".join(parts)
    return combined[:max_chars], total_chars


async def analyze_custom_template_with_weize(file_bytes: bytes, doc_type: str = "skripsi") -> dict[str, Any] | None:
    import json
    import httpx
    from backend.app.config import settings
    from backend.app.llm.client import is_weize_configured

    if not is_weize_configured():
        return None

    try:
        sample_text, total_chars = _extract_docx_format_sample(file_bytes)
    except Exception:
        return None

    primary = (settings.weize_format_model or "gpt-6.2-sol").strip()
    fallback = (settings.weize_format_fallback_model or "wz/deepseek-v4-pro-0813").strip()
    if total_chars > 45000 and fallback:
        model_queue = [m for m in [fallback, primary] if m]
    else:
        model_queue = [m for m in [primary, fallback] if m]
    model_queue = list(dict.fromkeys(model_queue))

    sys_prompt = (
        "Anda adalah analis struktur & pedoman penulisan karya ilmiah Indonesia yang sangat presisi. "
        "Tugas Anda membaca sampel dokumen template/pedoman .docx pengguna lalu mengeluarkan HANYA JSON valid "
        "(tanpa markdown code block) dengan skema persis berikut:\n"
        '{\n'
        '  "numbering_pattern": "deskripsi pola penomoran bab/sub-bab (mis. BAB I -> A. -> 1. -> a. atau 1. -> 1.1.)",\n'
        '  "citation_style": "footnote_turabian | bodynote_apa | ieee_numeric | other",\n'
        '  "detected_sections": ["daftar judul bab/bagian utama yang ditemukan"],\n'
        '  "layout_notes": "ringkasan gaya bahasa, bahasa abstrak, format tabel/daftar pustaka",\n'
        '  "writing_rules": ["aturan konkret 1 yang wajib diikuti AI penulis", "aturan konkret 2", "maks 6 poin"]\n'
        '}'
    )
    usr_prompt = (
        f"Jenis dokumen target: {(doc_type or 'skripsi').upper()}\n"
        f"Berikut struktur & sampel teks dari file .docx template pengguna:\n\n{sample_text}"
    )

    url = f"{settings.weize_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.weize_api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(connect=15.0, read=60.0, write=20.0, pool=15.0)) as client:
        for idx, model_id in enumerate(model_queue, start=1):
            try:
                print(f"[WeizeRouter Format] ({idx}/{len(model_queue)}) Membaca format dengan '{model_id}'...", flush=True)
                res = await client.post(
                    url,
                    headers=headers,
                    json={
                        "model": model_id,
                        "messages": [
                            {"role": "system", "content": sys_prompt},
                            {"role": "user", "content": usr_prompt},
                        ],
                        "temperature": 0.1,
                        "max_tokens": 1600,
                        "stream": False,
                    },
                )
                if res.status_code != 200:
                    print(f"[WeizeRouter Format Failover] '{model_id}' HTTP {res.status_code}", flush=True)
                    continue
                data = res.json()
                raw_content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_content.strip(), flags=re.IGNORECASE).strip()
                m_obj = re.search(r"\{[\s\S]*\}", cleaned)
                if not m_obj:
                    continue
                parsed = json.loads(m_obj.group(0))
                if not isinstance(parsed, dict):
                    continue
                parsed["format_model_used"] = model_id
                parsed["source_char_count"] = total_chars
                print(f"[WeizeRouter Format Sukses] Format berhasil dianalisa oleh '{model_id}'.", flush=True)
                return parsed
            except Exception as exc:
                print(f"[WeizeRouter Format Failover] '{model_id}' error: {type(exc).__name__}", flush=True)
                continue

    return None


def build_custom_format_writing_prompt(custom_style_profile: dict[str, Any] | None) -> str:
    if not isinstance(custom_style_profile, dict) or not custom_style_profile:
        return ""

    lines: list[str] = []
    summary = (custom_style_profile.get("summary") or "").strip()
    if summary:
        lines.append(f"- Profil Fisik Dokumen: {summary}")

    ai_fmt = custom_style_profile.get("ai_format_analysis")
    if isinstance(ai_fmt, dict):
        if ai_fmt.get("numbering_pattern"):
            lines.append(f"- Pola Penomoran Wajib: {ai_fmt['numbering_pattern']}")
        if ai_fmt.get("citation_style"):
            lines.append(f"- Gaya Sitasi Wajib: {ai_fmt['citation_style']}")
        if ai_fmt.get("layout_notes"):
            lines.append(f"- Catatan Gaya & Struktur: {ai_fmt['layout_notes']}")
        rules = ai_fmt.get("writing_rules") or []
        if isinstance(rules, list) and rules:
            for r in rules[:6]:
                if str(r).strip():
                    lines.append(f"- Aturan Template: {str(r).strip()}")

    if not lines:
        return ""
    return "ATURAN FORMAT KUSTOM DARI TEMPLATE PENGGUNA (WAJIB DITERAPKAN):\n" + "\n".join(lines)
