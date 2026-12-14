import io
import re
import random
import httpx
from typing import List, Dict, Any, Optional, Tuple


def _match_exact_pdf_page(src_obj: Dict[str, Any], sentence_ctx: str, used_pages: List[str]) -> str:
    """Cocokkan kalimat kutipan dengan isi teks tiap halaman PDF (raw['page_texts']) secara presisi."""
    raw_d = src_obj.get("raw") if isinstance(src_obj.get("raw"), dict) else {}
    page_texts = raw_d.get("page_texts") or {}
    if not isinstance(page_texts, dict) or not page_texts:
        return ""

    # Prioritas 1: Cocokkan dengan kartu kutipan hasil bacaan AI (9Router)
    ai_quotes = raw_d.get("ai_page_quotes") or []
    if isinstance(ai_quotes, list) and ai_quotes and sentence_ctx:
        s_toks = set(re.findall(r"[a-z0-9]{4,}", sentence_ctx.lower()))
        best_ai_score = 0
        best_ai_page = ""
        for aq in ai_quotes:
            if not isinstance(aq, dict):
                continue
            q_pg = str(aq.get("page") or "").strip()
            q_blob = f"{aq.get('topic', '')} {aq.get('quote', '')}".lower()
            q_toks = set(re.findall(r"[a-z0-9]{4,}", q_blob))
            overlap = float(len(s_toks & q_toks))
            cnt_used = used_pages.count(q_pg)
            if cnt_used > 0:
                overlap *= (0.30 ** cnt_used)
            if used_pages and used_pages[-1] == q_pg:
                overlap *= 0.40
            if overlap > best_ai_score and q_pg:
                best_ai_score = overlap
                best_ai_page = q_pg
        if best_ai_score >= 0.6 and best_ai_page:
            return best_ai_page

    sorted_pages = sorted(page_texts.keys(), key=lambda x: int(re.sub(r"\D", "", str(x)) or 0))
    stop_w = {
        "yang", "dengan", "untuk", "dalam", "pada", "oleh", "dari", "atau", "sebagai",
        "bahwa", "dapat", "secara", "hukum", "undang", "pasal", "tahun", "tentang",
        "tersebut", "merupakan", "adalah", "serta", "antara", "namun", "karena", "oleh"
    }
    q_words = [w for w in re.findall(r"[a-z0-9]{4,}", (sentence_ctx or "").lower()) if w not in stop_w]
    if not q_words:
        body_pages = sorted_pages[1:-1] if len(sorted_pages) > 3 else sorted_pages
        return str(body_pages[len(used_pages) % len(body_pages)])

    # Hitung frekuensi dokumen tiap kata agar istilah spesifik (misal 'quasi', '44', 'blacklist', 'per', 'reason') berbobot tinggi
    doc_freq: Dict[str, int] = {}
    page_token_sets: Dict[str, set] = {}
    for p_no in sorted_pages:
        toks = set(re.findall(r"[a-z0-9]{3,}", str(page_texts[p_no]).lower()))
        page_token_sets[str(p_no)] = toks
        for t in toks:
            doc_freq[t] = doc_freq.get(t, 0) + 1

    total_p = max(1, len(sorted_pages))
    scored = []
    for idx_p, p_no in enumerate(sorted_pages):
        p_str = str(p_no)
        toks = page_token_sets[p_str]
        score = 0.0
        for qw in q_words:
            if qw in toks:
                idf = 1.0 + (total_p / (1.0 + doc_freq.get(qw, 1)))
                score += idf
        # Penalti progresif agar seluruh halaman sumber terdistribusi merata dari BAB I sampai akhir
        if idx_p == 0 and len(sorted_pages) > 2:
            score *= 0.60
        cnt_used = used_pages.count(p_str)
        if cnt_used > 0:
            score *= (0.35 ** cnt_used)
        if used_pages and used_pages[-1] == p_str:
            score *= 0.45
        scored.append((score, p_str))

    scored.sort(key=lambda x: (-x[0], int(re.sub(r"\D", "", x[1]) or 0)))
    if scored and scored[0][0] > 0:
        return scored[0][1]

    body_pages = sorted_pages[1:-1] if len(sorted_pages) > 3 else sorted_pages
    return str(body_pages[len(used_pages) % len(body_pages)])

def _sanitize_footnotes_in_markdown(md_text: str, sources: Optional[List[Dict[str, Any]]] = None) -> str:
    """
    Normalisasi penanda kutipan seperti [^3, hlm. 41] atau [3, hlm. 41] menjadi footnote Turabian standar [^1]
    dengan blok definisi [^1]: ... di bawah bab, tanpa [hlm. ?], dan UU hanya mencantumkan nama UU tanpa halaman.
    """
    if not md_text:
        return md_text
    _used_pages_by_src: Dict[int, List[str]] = {}
    md_text = re.sub(r"\[\^(\d+)\]\s*[\(\[]\s*(?:hlm|hal)\.?\s*([0-9\-]+)\s*[\)\]]", r"[^\1, hlm. \2]", md_text, flags=re.IGNORECASE)

    from backend.app.citations.turabian import TurabianFormatter

    # Kumpulkan definisi footnote yang sudah ada
    existing_defs: Dict[str, str] = {}
    for m in re.finditer(r"(?m)^\[\^(\d+)\]:\s*(.+)$", md_text):
        existing_defs[m.group(1)] = m.group(2).strip()

    # Hapus baris definisi lama agar bisa disusun ulang berurutan & bersih
    body = re.sub(r"(?m)^\[\^\d+\]:\s*.+\n?", "", md_text).strip()
    body = re.sub(r"\n+###\s*Catatan Kaki\s*$", "", body, flags=re.IGNORECASE).strip()

    # Pola gabungan yang sering ditulis LLM: [^3, hlm. 41] atau [3, hlm. 41] atau [^3]
    cite_pat = re.compile(r"\[\^?(\d+)(?:\s*,\s*(?:hlm\.?|hal\.?|p\.?|pp\.?)?\s*([0-9\-]+|\?))?\](?:\s*,\s*(?:hlm\.?|hal\.?|p\.?|pp\.?)\s*([0-9\-]+))?", flags=re.IGNORECASE)

    new_defs: List[str] = []
    seen_sources: Dict[int, bool] = {}

    def _replace_cite(m):
        src_idx_raw = int(m.group(1))
        page_raw = (m.group(2) or m.group(3) or "").strip()
        if page_raw == "?":
            page_raw = ""

        fn_num = len(new_defs) + 1
        src_obj = None
        if sources and 1 <= src_idx_raw <= len(sources):
            src_obj = sources[src_idx_raw - 1]

        if src_obj:
            is_first = not seen_sources.get(src_idx_raw, False)
            seen_sources[src_idx_raw] = True
            if not page_raw and isinstance(src_obj, dict):
                m_p = re.search(r"(\d+)", str(src_obj.get("pages") or ""))
                if m_p:
                    page_raw = m_p.group(1)
                else:
                    raw_d = src_obj.get("raw") if isinstance(src_obj.get("raw"), dict) else {}
                    p_texts = raw_d.get("page_texts") or {}
                    if isinstance(p_texts, dict) and p_texts:
                        ctx_before = body[max(0, m.start() - 220):m.start()].lower()
                        q_set = set(re.findall(r"[a-z]{5,}", ctx_before))
                        best_p, best_sc = "", 0
                        for pk, pv in p_texts.items():
                            sc = len(q_set & set(re.findall(r"[a-z]{5,}", str(pv).lower())))
                            if sc > best_sc:
                                best_sc, best_p = sc, str(pk)
                        if best_p:
                            page_raw = best_p
            if not page_raw and isinstance(src_obj, dict):
                m_p = re.search(r"(\d+)", str(src_obj.get("pages") or ""))
                if m_p:
                    page_raw = m_p.group(1)
                else:
                    raw_d = src_obj.get("raw") if isinstance(src_obj.get("raw"), dict) else {}
                    p_texts = raw_d.get("page_texts") or {}
                    if isinstance(p_texts, dict) and p_texts:
                        ctx_before = body[max(0, m.start() - 220):m.start()].lower()
                        q_set = set(re.findall(r"[a-z]{5,}", ctx_before))
                        best_p, best_sc = "", 0
                        for pk, pv in p_texts.items():
                            sc = len(q_set & set(re.findall(r"[a-z]{5,}", str(pv).lower())))
                            if sc > best_sc:
                                best_sc, best_p = sc, str(pk)
                        if best_p:
                            page_raw = best_p
            fn_text = TurabianFormatter.generate_footnote(src_obj, page=page_raw or None, is_first=is_first)
        elif str(src_idx_raw) in existing_defs:
            fn_text = existing_defs[str(src_idx_raw)]
            if page_raw and "hlm." not in fn_text.lower() and not re.search(r"\b(Undang-Undang|UU\s+No)\b", fn_text, re.I):
                fn_text = fn_text.rstrip(".") + f", hlm. {page_raw}."
        else:
            if str(src_idx_raw) in existing_defs and not existing_defs[str(src_idx_raw)].startswith("Sumber referensi"):
                fn_text = existing_defs[str(src_idx_raw)]
            else:
                return f"[^{src_idx_raw}]"

        # Pastikan UU tidak pernah mencantumkan halaman
        m_uu = re.search(
            r"((?:Undang-Undang|UU|Peraturan\s+Pemerintah|PP|Peraturan\s+Presiden|Perpres|Peraturan\s+Menteri|Permen|Kitab\s+Undang-Undang|KUH[A-Za-z]*)[^,;.\"\(\n]*?(?:Nomor|No\.?)\s*\d+\s*Tahun\s*\d{4}(?:\s+tentang\s+[^,;.\"\(\n]+)?)",
            fn_text,
            flags=re.IGNORECASE,
        )
        if m_uu:
            uu_clean = re.sub(r"\s+", " ", m_uu.group(1)).strip().rstrip(".,;:")
            fn_text = f"{uu_clean}."

        fn_text = re.sub(r",?\s*\[?hlm\.?\s*\?\]?", "", fn_text, flags=re.IGNORECASE)
        fn_text = re.sub(r",\s*\.", ".", fn_text)
        new_defs.append(f"[^{fn_num}]: {fn_text}")
        return f"[^{fn_num}]"

    body = cite_pat.sub(_replace_cite, body)
    body = re.sub(r",?\s*\[?hlm\.?\s*\?\]?", "", body, flags=re.IGNORECASE)

    if new_defs:
        return body + "\n\n### Catatan Kaki\n" + "\n".join(new_defs)
    return body



class CitationMixin:
    @staticmethod
    def _format_author_normal(src: Dict[str, Any]) -> str:
        """Format nama untuk footnote: Nama Depan Nama Belakang (bukan dibalik)."""
        authors = src.get("authors") or []
        names = []
        for a in authors:
            if isinstance(a, dict):
                giv = (a.get("given") or "").strip()
                fam = (a.get("family") or "").strip()
                full = f"{giv} {fam}".strip()
                if full:
                    names.append(full)
            elif isinstance(a, str) and a.strip():
                names.append(a.strip())

        if not names:
            return "Anonim"
        if len(names) == 1:
            return names[0]
        if len(names) == 2:
            return f"{names[0]} dan {names[1]}"
        return f"{names[0]}, dkk."

    @staticmethod
    def _resolve_pages(src: Dict[str, Any]) -> str:
        pages = (src.get("pages") or "").strip()
        if pages:
            return pages

        raw = src.get("raw_json") or src.get("raw") or {}
        if isinstance(raw, dict):
            if raw.get("pages"):
                return str(raw["pages"]).strip()
            if raw.get("page"):
                return str(raw["page"]).strip()
            biblio = raw.get("biblio") or {}
            fp = str(biblio.get("first_page") or "").strip()
            lp = str(biblio.get("last_page") or "").strip()
            if fp and lp:
                return f"{fp}-{lp}" if fp != lp else fp
            if fp:
                return fp

        doi = (src.get("doi") or "").replace("https://doi.org/", "").replace("http://doi.org/", "").strip()
        if doi:
            try:
                r = httpx.get(f"https://api.crossref.org/works/{doi}", timeout=5.0)
                if r.status_code == 200:
                    page_val = (r.json().get("message") or {}).get("page", "")
                    if page_val:
                        return str(page_val).strip()
            except Exception:
                pass

        return ""

    @staticmethod
    def _parse_page_bounds(pages_str: str) -> Optional[Tuple[int, int]]:
        """Memecah string '145-162' menjadi (145, 162) jika berbentuk rentang angka."""
        if not pages_str:
            return None
        m = re.match(r"^\s*(\d+)\s*[-–—]\s*(\d+)\s*$", pages_str)
        if m:
            start_p, end_p = int(m.group(1)), int(m.group(2))
            if end_p >= start_p:
                return (start_p, end_p)
        single = re.match(r"^\s*(\d+)\s*$", pages_str)
        if single:
            val = int(single.group(1))
            return (val, val)
        return None

    @staticmethod
    def _extract_pdf_page_snippets(src: Dict[str, Any], start_page: Optional[int] = None) -> str:
        """Membaca teks per halaman PDF dari cache lokal atau mengunduhnya via curl_cffi."""
        import os
        src_id = src.get("id")
        cache_path = os.path.join("backend", "data", "pdfs", f"source_{src_id}.pdf") if src_id else ""
        pdf_bytes = b""

        if cache_path and os.path.exists(cache_path) and os.path.getsize(cache_path) > 1024:
            with open(cache_path, "rb") as f:
                pdf_bytes = f.read()
        else:
            pdf_url = (src.get("oa_url") or src.get("url") or "").strip()
            if not pdf_url:
                return ""
            try:
                from curl_cffi import requests as cffi_req
                res = cffi_req.get(pdf_url, impersonate="chrome", timeout=15, allow_redirects=True)
                if res.status_code == 200 and b"%PDF" in res.content[:1024]:
                    pdf_bytes = res.content
                    if cache_path:
                        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                        with open(cache_path, "wb") as f:
                            f.write(pdf_bytes)
            except Exception:
                return ""

        if not pdf_bytes:
            return ""

        snippets = []
        base_num = start_page if start_page and start_page > 0 else 1
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(pdf_bytes))
            for idx, page in enumerate(reader.pages[:20]):
                txt = re.sub(r"\s+", " ", (page.extract_text() or "")).strip()
                if txt:
                    real_page = base_num + idx
                    pasal_hits = sorted(set(re.findall(r"\bPasal\s+\d+[A-Z]?(?:\s+ayat\s*\(\d+\))?", txt, flags=re.IGNORECASE)))
                    pasal_info = f" [Pasal ditemukan: {', '.join(pasal_hits[:8])}]" if pasal_hits else ""
                    snippets.append(f"      [Halaman {real_page}]{pasal_info}: {txt[:900]}...")
            if snippets:
                return "\n".join(snippets)
        except Exception:
            pass
        return ""

    @staticmethod
    def _format_footnote_template(src: Dict[str, Any]) -> Tuple[str, str]:
        """Mengembalikan (template_footnote_dengan_slot_halaman, petunjuk_rentang_halaman)."""
        author_str = CitationMixin._format_author_normal(src)
        title = (src.get("title") or "Tanpa Judul").rstrip(".")
        venue = (src.get("venue") or src.get("publisher") or "").strip()
        year = src.get("year") or "t.t."
        vol = src.get("volume")
        issue = src.get("issue")

        pages = CitationMixin._resolve_pages(src)
        bounds = CitationMixin._parse_page_bounds(pages)
        manual_hints = src.get("manual_page_hints") or {}

        if manual_hints:
            page_slot = "hlm. [PILIH_DARI_PETUNJUK_MANUAL]"
            page_rule = f"Gunakan nomor halaman dari petunjuk manual penulis: {manual_hints}"
        elif bounds:
            start_p, end_p = bounds
            if start_p == end_p:
                page_slot = f"hlm. {start_p}"
                page_rule = f"Artikel ini hanya 1 halaman, gunakan hlm. {start_p}."
            else:
                early_end = min(start_p + 2, end_p)
                late_start = max(end_p - 2, start_p)
                page_slot = "hlm. [NOMOR_HALAMAN_SPESIFIK]"
                page_rule = (
                    f"Rentang halaman valid artikel: {start_p} sampai {end_p} (Total {end_p - start_p + 1} hlm). "
                    f"WAJIB pilih 1 nomor halaman spesifik di antara {start_p}-{end_p} sesuai bagian yang dikutip "
                    f"(misal: hlm. {start_p} atau {early_end} jika mengutip latar belakang/konsep/definisi; "
                    f"hlm. {late_start} atau {end_p} jika mengutip hasil/pembahasan akhir/kesimpulan). "
                    f"DILARANG menulis rentang penuh 'hlm. {start_p}-{end_p}'."
                )
        elif pages:
            page_slot = f"hlm. {pages}"
            page_rule = f"Gunakan kode halaman artikel: hlm. {pages}."
        else:
            page_slot = "hlm. [hlm. ?]"
            page_rule = "Metadata halaman tidak tersedia di database, tulis hlm. [hlm. ?]."

        pub_parts = []
        if venue:
            pub_parts.append(venue)
        if vol:
            pub_parts.append(f"Vol. {vol}")
        if issue:
            pub_parts.append(f"No. {issue}")
        pub_str = ", ".join(pub_parts)

        raw_doi = (src.get("doi") or "").strip()
        doi_url = ""
        if raw_doi:
            doi_url = raw_doi if raw_doi.startswith(("http://", "https://")) else f"https://doi.org/{raw_doi}"

        if pub_str:
            base = f"{author_str}, *{title}*, {pub_str} ({year}), {page_slot}"
        else:
            base = f"{author_str}, *{title}* ({year}), {page_slot}"

        template = f"{base}, {doi_url}." if doi_url else f"{base}."
        return template, page_rule


    @staticmethod
    def _strip_footnotes_from_conclusion(content_md: str) -> str:
        """Menjamin Bab Penutup 100% murni tanpa tanda footnote [^N] maupun blok Catatan Kaki."""
        if not content_md:
            return content_md
        # Buang blok Catatan Kaki di bagian bawah jika ada
        body_only = re.split(r"\n+###\s*Catatan Kaki[\s\S]*$", content_md, maxsplit=1, flags=re.IGNORECASE)[0]
        # Hapus seluruh marker sitasi [^1], [^2], dst. di dalam teks
        body_only = re.sub(r"\[\^\d+\]", "", body_only)
        # Rapikan spasi ganda sebelum tanda baca akibat penghapusan marker
        body_only = re.sub(r"\s+([.,;:!?])", r"\1", body_only)
        return body_only.strip()

    @staticmethod
    def _normalize_op_cit_footnotes(content_md: str, sources: List[Dict[str, Any]]) -> str:
        """Memastikan pengulangan footnote otomatis memakai 'Ibid., hlm. X.' atau 'Nama Penulis, *et al.*, hlm. X.'."""
        if not content_md or "Catatan Kaki" not in content_md:
            return content_md

        parts = re.split(r"(###\s*Catatan Kaki\s*\(Footnote\))", content_md, maxsplit=1)
        if len(parts) < 3:
            return content_md

        body_part, heading_part, fn_block = parts[0], parts[1], parts[2]
        fn_lines = fn_block.strip().splitlines()

        source_signatures = []
        for idx, s in enumerate(sources):
            author_full = CitationMixin._format_author_normal(s)
            # Ambil nama utama penulis (misal: "Ahmadi", "Praja, dkk.", "Alfiana dan Riani")
            raw_authors = s.get("authors") or []
            if len(raw_authors) == 1:
                first_author_last = raw_authors[0].strip().split()[-1]
            elif len(raw_authors) == 2:
                a1 = raw_authors[0].strip().split()[-1]
                a2 = raw_authors[1].strip().split()[-1]
                first_author_last = f"{a1} dan {a2}"
            elif len(raw_authors) > 2:
                first_author_last = f"{raw_authors[0].strip().split()[-1]}, dkk."
            else:
                first_author_last = author_full.split(",")[0].strip()

            words = [w for w in re.findall(r"[a-z0-9]+", (s.get("title") or "").lower()) if len(w) > 2]
            short_title_key = "".join(words[:3])
            doi_clean = (s.get("doi") or "").replace("https://doi.org/", "").strip().lower()
            source_signatures.append({
                "idx": idx,
                "author_short": first_author_last or author_full,
                "author_tokens": [t.lower() for t in re.findall(r"[a-z]{3,}", author_full)],
                "title_key": short_title_key,
                "doi_key": doi_clean,
            })

        seen_sources = set()
        last_source_idx = None
        updated_lines = []

        for line in fn_lines:
            m = re.match(r"^\[\^(\d+)\]:\s*(.+)$", line.strip())
            if not m:
                updated_lines.append(line)
                continue

            fn_num = m.group(1)
            fn_text = m.group(2).strip()

            m_page = re.search(r"(hlm\.\s*[0-9]+(?:\s*[-??]\s*[0-9]+)?)", fn_text, flags=re.IGNORECASE)
            page_str = m_page.group(1) if m_page else "hlm. 1"

            if re.match(r"^\*?ibid\.?\*?", fn_text, flags=re.IGNORECASE):
                updated_lines.append(f"[^{fn_num}]: *Ibid.*, {page_str}.")
                continue

            matched_sig = None
            fn_lower = fn_text.lower()
            fn_alnum = re.sub(r"[^a-z0-9]", "", fn_lower)

            for sig in source_signatures:
                if sig["doi_key"] and sig["doi_key"] in fn_lower:
                    matched_sig = sig
                    break
                if sig["title_key"] and len(sig["title_key"]) >= 8 and sig["title_key"] in fn_alnum:
                    matched_sig = sig
                    break

            if not matched_sig:
                for sig in source_signatures:
                    if sig["author_tokens"] and any(tok in fn_lower[:60] for tok in sig["author_tokens"]):
                        matched_sig = sig
                        break

            if matched_sig:
                s_idx = matched_sig["idx"]
                if s_idx in seen_sources:
                    if last_source_idx == s_idx:
                        updated_lines.append(f"[^{fn_num}]: *Ibid.*, {page_str}.")
                    else:
                        updated_lines.append(f"[^{fn_num}]: {matched_sig['author_short']}, *et al.*, {page_str}.")
                else:
                    seen_sources.add(s_idx)
                    updated_lines.append(f"[^{fn_num}]: {fn_text}")
                last_source_idx = s_idx
            else:
                updated_lines.append(f"[^{fn_num}]: {fn_text}")
                last_source_idx = None

        return f"{body_part}{heading_part}\n" + "\n".join(updated_lines)

