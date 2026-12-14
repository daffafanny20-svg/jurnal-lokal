import io
import re
import httpx
from backend.app.models import Source


def _download_pdf_bytes(url: str, source_id: int = 0) -> bytes:
    import os
    from backend.app.auth.security import validate_safe_public_url

    cache_path = os.path.join("backend", "data", "pdfs", f"source_{source_id}.pdf") if source_id else ""
    if cache_path and os.path.exists(cache_path) and os.path.getsize(cache_path) > 1024:
        with open(cache_path, "rb") as f:
            return f.read()
    try:
        safe_url = validate_safe_public_url(url)
        from curl_cffi import requests as cffi_req
        res = cffi_req.get(safe_url, impersonate="chrome", timeout=20, allow_redirects=True)
        if res.status_code == 200 and b"%PDF" in res.content[:1024]:
            if cache_path:
                os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                with open(cache_path, "wb") as f:
                    f.write(res.content)
            return res.content
    except Exception:
        pass
    return b""


def _extract_clean_doi(source: Source) -> str:
    candidates = [source.doi or "", source.url or ""]
    if isinstance(source.raw, dict):
        candidates.append(str(source.raw.get("doi") or ""))
        candidates.append(str(source.raw.get("DOI") or ""))
    for text in candidates:
        m = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", text)
        if m:
            return m.group(1).rstrip(".")
    return ""


def _extract_meta_content(html_text: str, meta_name: str) -> str:
    pattern = rf'<meta[^>]+name=["\']{re.escape(meta_name)}["\'][^>]+content=["\']([^"\']+)["\']'
    m = re.search(pattern, html_text, flags=re.IGNORECASE)
    if m:
        return m.group(1).strip()
    pattern_rev = rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']{re.escape(meta_name)}["\']'
    m_rev = re.search(pattern_rev, html_text, flags=re.IGNORECASE)
    return m_rev.group(1).strip() if m_rev else ""


def _extract_pages_from_ojs_html(html_text: str) -> str:
    # 1. Cek meta tag standar OJS
    fp = _extract_meta_content(html_text, "citation_firstpage")
    lp = _extract_meta_content(html_text, "citation_lastpage")
    if fp and lp:
        return f"{fp}-{lp}" if fp != lp else fp
    if fp:
        return fp

    # 2. Cek teks di badan halaman OJS (contoh: "Pages: 112-125" atau "Halaman 112 - 125")
    body_patterns = [
        r"(?:pages|halaman|hlm|pp)\.?\s*[:\-]?\s*(\d{1,4}\s*[-–—]\s*\d{1,4})",
        r'class=["\'][^"\']*pages[^"\']*["\'][^>]*>\s*(\d{1,4}\s*[-–—]\s*\d{1,4})',
    ]
    for pat in body_patterns:
        m = re.search(pat, html_text, flags=re.IGNORECASE)
        if m:
            return re.sub(r"\s+", "", m.group(1))
    return ""


async def _enrich_source_pagination(source: Source, client: httpx.AsyncClient) -> bool:
    """Ekstrak halaman, volume, issue, DOI, dan PDF URL dari metadata lokal, Crossref, OpenAlex, Semantic Scholar, dan halaman OJS."""
    updated = False
    raw = source.raw if isinstance(source.raw, dict) else {}

    clean_doi = _extract_clean_doi(source)
    if clean_doi and not source.doi:
        source.doi = clean_doi
        updated = True

    # 1. Cek metadata mentah di database
    if not source.pages:
        biblio = raw.get("biblio") if isinstance(raw.get("biblio"), dict) else {}
        fp = str(biblio.get("first_page") or "").strip()
        lp = str(biblio.get("last_page") or "").strip()
        if fp and lp:
            source.pages = f"{fp}-{lp}" if fp != lp else fp
            updated = True
        elif fp:
            source.pages = fp
            updated = True
        elif raw.get("pages"):
            source.pages = str(raw["pages"]).strip()
            updated = True
        elif raw.get("page"):
            source.pages = str(raw["page"]).strip()
            updated = True

        if not source.volume and biblio.get("volume"):
            source.volume = str(biblio["volume"]).strip()
            updated = True
        if not source.issue and biblio.get("issue"):
            source.issue = str(biblio["issue"]).strip()
            updated = True

    # 2. Ambil dari Crossref API (DOI atau pencarian judul)
    if not source.pages:
        try:
            cr_url = (
                f"https://api.crossref.org/works/{clean_doi}"
                if clean_doi
                else f"https://api.crossref.org/works?query.title={httpx.QueryParams({'q': source.title})['q']}&rows=1"
            )
            res = await client.get(cr_url, timeout=6.0)
            if res.status_code == 200:
                msg = res.json().get("message") or {}
                item = msg if clean_doi else ((msg.get("items") or [None])[0] or {})
                page_val = item.get("page") or item.get("article-number")
                if page_val:
                    source.pages = str(page_val).strip()
                    updated = True
                if not source.volume and item.get("volume"):
                    source.volume = str(item["volume"]).strip()
                    updated = True
                if not source.issue and item.get("issue"):
                    source.issue = str(item["issue"]).strip()
                    updated = True
        except Exception:
            pass

    # 3. Ambil dari OpenAlex API
    if not source.pages:
        try:
            oa_url = (
                f"https://api.openalex.org/works/https://doi.org/{clean_doi}"
                if clean_doi
                else f"https://api.openalex.org/works?search={httpx.QueryParams({'q': source.title})['q']}&per-page=1"
            )
            res = await client.get(oa_url, timeout=6.0)
            if res.status_code == 200:
                data = res.json()
                work = data if clean_doi else ((data.get("results") or [None])[0] or {})
                biblio = work.get("biblio") if isinstance(work.get("biblio"), dict) else {}
                fp = str(biblio.get("first_page") or "").strip()
                lp = str(biblio.get("last_page") or "").strip()
                if fp and lp:
                    source.pages = f"{fp}-{lp}" if fp != lp else fp
                    updated = True
                elif fp:
                    source.pages = fp
                    updated = True
                if not source.volume and biblio.get("volume"):
                    source.volume = str(biblio["volume"]).strip()
                    updated = True
                if not source.issue and biblio.get("issue"):
                    source.issue = str(biblio["issue"]).strip()
                    updated = True
        except Exception:
            pass

    # 4. Ambil dari Semantic Scholar Graph API (sering menyimpan jurnal OJS Indonesia)
    if not source.pages and clean_doi:
        try:
            ss_res = await client.get(
                f"https://api.semanticscholar.org/graph/v1/paper/DOI:{clean_doi}?fields=journal,openAccessPdf",
                timeout=6.0,
            )
            if ss_res.status_code == 200:
                ss_data = ss_res.json()
                j_info = ss_data.get("journal") or {}
                if j_info.get("pages"):
                    source.pages = str(j_info["pages"]).strip()
                    updated = True
                if not source.volume and j_info.get("volume"):
                    source.volume = str(j_info["volume"]).strip()
                    updated = True
                oa_pdf = (ss_data.get("openAccessPdf") or {}).get("url")
                if not source.oa_url and oa_pdf:
                    source.oa_url = oa_pdf
                    updated = True
        except Exception:
            pass

    # 5. Buka semua kandidat landing page OJS (source.url, source.oa_url, doi.org) agar DOI 404 dilewati
    candidate_urls = []
    for u in [(source.url or "").strip(), (source.oa_url or "").strip(), f"https://doi.org/{clean_doi}" if clean_doi else ""]:
        if u and u not in candidate_urls:
            candidate_urls.append(u)

    if (not source.pages or not source.oa_url) and candidate_urls:
        from backend.app.auth.security import validate_safe_public_url
        for landing_url in candidate_urls:
            try:
                safe_landing = validate_safe_public_url(landing_url)
                res = await client.get(
                    safe_landing,
                    timeout=9.0,
                    follow_redirects=True,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    },
                )
                if res.status_code == 200 and "text/html" in (res.headers.get("content-type") or ""):
                    html = res.text
                    if not source.pages:
                        extracted_pages = _extract_pages_from_ojs_html(html)
                        if extracted_pages:
                            source.pages = extracted_pages
                            updated = True

                    if not source.volume:
                        vol = _extract_meta_content(html, "citation_volume")
                        if vol:
                            source.volume = vol
                            updated = True
                    if not source.issue:
                        iss = _extract_meta_content(html, "citation_issue")
                        if iss:
                            source.issue = iss
                            updated = True
                    if not source.oa_url:
                        pdf_link = _extract_meta_content(html, "citation_pdf_url")
                        if not pdf_link:
                            m_pdf = re.search(r'href=["\']([^"\']+/article/download/[^"\']+)["\']', html, flags=re.IGNORECASE)
                            if m_pdf:
                                pdf_link = m_pdf.group(1)
                        if pdf_link:
                            source.oa_url = pdf_link
                            updated = True
                    if source.pages:
                        break
            except Exception:
                pass

    # 6. Jika source.url adalah tautan PDF (misal CORE.ac.uk), salin ke oa_url dan ekstrak halaman dari isi PDF
    if not source.oa_url and source.url and (".pdf" in source.url.lower() or "core.ac.uk/download" in source.url.lower()):
        source.oa_url = source.url.strip()
        updated = True

    # 6a. Jika tautan berasal dari core.ac.uk, ambil metadata dari CORE API v3
    if not source.pages and source.oa_url and "core.ac.uk/download/" in source.oa_url.lower():
        m_core = re.search(r"core\.ac\.uk/download/(\d+)", source.oa_url)
        if m_core:
            try:
                c_res = await client.get(f"https://api.core.ac.uk/v3/works/{m_core.group(1)}", timeout=8.0)
                if c_res.status_code == 200:
                    c_data = c_res.json()
                    p_start = str(c_data.get("pageStart") or "").strip()
                    p_end = str(c_data.get("pageEnd") or "").strip()
                    if p_start and p_end:
                        source.pages = f"{p_start}-{p_end}" if p_start != p_end else p_start
                        updated = True
                    elif c_data.get("fullText"):
                        ft = c_data["fullText"]
                        m_fp = re.search(r"(?:pp\.|hlm\.|hal\.|pages?)\s*(\d{1,4})\s*[-??]\s*(\d{1,4})", ft[:1500], flags=re.IGNORECASE)
                        if m_fp:
                            source.pages = f"{m_fp.group(1)}-{m_fp.group(2)}"
                            updated = True
            except Exception:
                pass

    if (not source.pages or True) and source.oa_url:
        pdf_bytes = _download_pdf_bytes(source.oa_url, source.id)
        if pdf_bytes and not source.pages:
            try:
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(pdf_bytes))
                total_pdf_pages = len(reader.pages)
                if total_pdf_pages > 0:
                    first_txt = reader.pages[0].extract_text() or ""
                    last_txt = reader.pages[-1].extract_text() or ""
                    m_fp = re.search(r"(?:pp\.|hlm\.|hal\.|pages?)\s*(\d{1,4})\s*[-??]\s*(\d{1,4})", first_txt, flags=re.IGNORECASE)
                    if m_fp:
                        source.pages = f"{m_fp.group(1)}-{m_fp.group(2)}"
                        updated = True
                    else:
                        nums_first = [int(n) for n in re.findall(r"\b(\d{1,4})\b", first_txt[:500] + " " + first_txt[-300:]) if 0 < int(n) < 1900]
                        nums_last = [int(n) for n in re.findall(r"\b(\d{1,4})\b", last_txt[:500] + " " + last_txt[-300:]) if 0 < int(n) < 1900]
                        matched_range = None
                        for p1 in nums_first:
                            expected_p2 = p1 + total_pdf_pages - 1
                            if expected_p2 in nums_last and expected_p2 > p1:
                                matched_range = f"{p1}-{expected_p2}"
                                break
                        source.pages = matched_range or (f"1-{total_pdf_pages}" if total_pdf_pages > 1 else "1")
                        updated = True
            except Exception:
                pass

    return updated
