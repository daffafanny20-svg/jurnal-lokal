from dotenv import load_dotenv
load_dotenv(".env")
import asyncio
import threading

_UINSATU_BROWSER_LOCK = threading.Lock()
import html
import os
import re
from typing import List, Optional, Dict, Any, Tuple
from urllib.parse import urljoin, urlencode
import httpx
from backend.app.sources.base import SourceDTO, AuthorDTO



def _safe_get_html(page, max_wait_sec: int = 35) -> str:
    import time
    deadline = time.time() + max_wait_sec
    last_html = ""
    while time.time() < deadline:
        try:
            page.wait_for_load_state("domcontentloaded", timeout=3000)
            html = page.content()
            last_html = html
            lower = html.lower()
            is_cf = any(marker in lower for marker in [
                "just a moment",
                "cf-browser-verification",
                "challenge-platform",
                "verify you are human",
                "checking your browser",
            ])
            if not is_cf and len(html) > 800:
                return html
        except Exception:
            pass
        page.wait_for_timeout(1200)
    return last_html

class RepoUinsatuAdapter:
    name: str = "Repositori & Publikasi UIN SATU Tulungagung"
    enabled: bool = True
    BASE_URL: str = "https://repo.uinsatu.ac.id"
    BOOK_VIEW_URL: str = "https://repo.uinsatu.ac.id/view/doctype/book/"
    PROFILE_DIR: str = os.path.join("data", "pw_uinsatu_profile")

    @staticmethod
    def _clean_html(raw: str) -> str:
        text = re.sub(r"<[^>]+>", " ", raw or "")
        text = html.unescape(text)
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def _parse_authors_str(raw_authors: str) -> List[AuthorDTO]:
        authors: List[AuthorDTO] = []
        if not raw_authors:
            return authors
        chunks = re.split(r";|\s+and\s+|\s+dan\s+", raw_authors)
        for ch in chunks:
            ch = ch.strip(" ,.")
            if not ch:
                continue
            if "," in ch:
                fam, giv = [p.strip() for p in ch.split(",", 1)]
                authors.append(AuthorDTO(given=giv or None, family=fam or None))
            else:
                parts = ch.split()
                if len(parts) > 1:
                    authors.append(AuthorDTO(given=" ".join(parts[:-1]), family=parts[-1]))
                else:
                    authors.append(AuthorDTO(family=ch))
        return authors

    @staticmethod
    def _classify_doc_type(oa_type: str, title: str, landing_url: str, venue: str) -> str:
        t_low = (oa_type or "").lower().strip()
        combined = f"{title} {landing_url} {venue}".lower()

        if t_low in ("book", "monograph", "reference-book", "edited-book", "book-chapter", "book_section"):
            return "book"
        if t_low in ("dissertation", "thesis"):
            return "thesis"
        if t_low in ("proceedings-article", "proceedings", "conference_item"):
            return "proceedings-article"

        if re.search(r"\b(skripsi|tesis|disertasi|undergraduate thesis|masters thesis)\b", combined):
            return "thesis"
        if "repo.uinsatu.ac.id" in landing_url.lower() and not re.search(r"\b(jurnal|journal|vol\.|no\.)\b", combined):
            return "thesis"
        if re.search(r"\b(buku ajar|buku referensi|monograf|pengantar hukum|pengantar ilmu)\b", combined):
            return "book"
        return "journal-article"

    def _parse_eprints_list_html(
        self, html_text: str, q_tokens: List[str], year_from: Optional[int], seen: set, force_type: Optional[str] = None
    ) -> List[SourceDTO]:
        items: List[SourceDTO] = []
        entries = re.findall(r"<(?:p|li|tr)[^>]*>(.*?)</(?:p|li|tr)>", html_text, flags=re.IGNORECASE | re.DOTALL)
        for item_html in entries:
            m_link = re.search(
                r'<a[^>]+href=["\'](https?://repo\.uinsatu\.ac\.id/(?:id/eprint/)?\d+/?|/\d+/?)["\'][^>]*>(.*?)</a>',
                item_html,
                flags=re.IGNORECASE | re.DOTALL,
            )
            if not m_link:
                continue
            item_url = urljoin(self.BASE_URL, m_link.group(1))
            if item_url in seen:
                continue

            title = self._clean_html(m_link.group(2))
            if len(title) < 5:
                continue

            plain = self._clean_html(item_html)
            if q_tokens and not any(tok in plain.lower() for tok in q_tokens):
                continue

            m_yr = re.search(r"\((\d{4})\)", plain)
            yr = int(m_yr.group(1)) if m_yr else None
            if year_from and yr and yr < int(year_from):
                continue

            seen.add(item_url)
            raw_au = plain.split("(")[0].strip(" ,.") if "(" in plain else ""
            authors = self._parse_authors_str(raw_au) if len(raw_au) <= 140 else []

            doc_type = force_type or self._classify_doc_type("", title, item_url, plain)
            items.append(
                SourceDTO(
                    title=title,
                    authors=authors,
                    year=yr,
                    type=doc_type,
                    venue="Institutional Repository UIN Sayyid Ali Rahmatullah Tulungagung",
                    publisher="UIN Sayyid Ali Rahmatullah Tulungagung",
                    city="Tulungagung",
                    url=item_url,
                    language="id",
                    origin_db="repo_uinsatu",
                    external_id=item_url.rstrip("/").split("/")[-1],
                    flags={
                        "institution": "UIN Sayyid Ali Rahmatullah Tulungagung",
                        "doctype_mapped": doc_type,
                    },
                )
            )
        return items

    def _extract_eprints_table_fields(self, detail_html: str) -> Dict[str, str]:
        """Membaca tabel metadata EPrints (<tr><th>Label:</th><td>Nilai</td></tr>) sebagai pelengkap meta-tag."""
        fields: Dict[str, str] = {}
        for m in re.finditer(r"<tr[^>]*>\s*<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>\s*</tr>", detail_html, re.I | re.S):
            label = self._clean_html(m.group(1)).rstrip(":").lower()
            val = self._clean_html(m.group(2))
            if label and val and val.lower() not in ("uncontrolled", "not applicable", "-"):
                fields[label] = val
        return fields

    @staticmethod
    def _extract_pdf_page_quote(pdf_bytes: bytes, query: str) -> Tuple[Optional[str], Optional[str]]:
        """Memindai tiap halaman PDF untuk menemukan nomor halaman spesifik dan potongan kalimat kutipan."""
        q_tokens = [
            w for w in re.findall(r"[a-zA-Z0-9]{3,}", (query or "").lower())
            if w not in {"dan", "yang", "dalam", "untuk", "pada", "dari", "dengan", "tentang"}
        ]
        if not pdf_bytes or not q_tokens:
            return None, None

        pages_text: List[Tuple[int, str]] = []
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            for i in range(min(len(doc), 120)):
                txt = doc[i].get_text("text") or ""
                if txt.strip():
                    pages_text.append((i + 1, txt))
            doc.close()
        except Exception:
            try:
                import io
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(pdf_bytes))
                for i, pg in enumerate(reader.pages[:120]):
                    txt = pg.extract_text() or ""
                    if txt.strip():
                        pages_text.append((i + 1, txt))
            except Exception:
                return None, None

        best_score = 0
        best_page: Optional[int] = None
        best_quote: Optional[str] = None

        for page_num, raw_txt in pages_text:
            # Lewati halaman cover/daftar isi awal jika skor rendah
            clean_txt = re.sub(r"\s+", " ", raw_txt).strip()
            low_txt = clean_txt.lower()
            score = sum(low_txt.count(tok) for tok in q_tokens)
            # Bonus bila semua kata kunci muncul di halaman yang sama
            if all(tok in low_txt for tok in q_tokens):
                score += 10
            if score > best_score and len(clean_txt) > 120:
                best_score = score
                best_page = page_num
                # Ambil 1-2 kalimat paling relevan di sekitar kata kunci pertama yang ditemukan
                first_pos = min((low_txt.find(t) for t in q_tokens if t in low_txt), default=0)
                start = max(0, first_pos - 120)
                end = min(len(clean_txt), first_pos + 260)
                snippet = clean_txt[start:end].strip()
                best_quote = f"...{snippet}..."

        if best_page and best_quote:
            return str(best_page), best_quote
        return None, None

    @staticmethod
    def _extract_doi_from_sources(metas: Dict[str, List[str]], tbl: Dict[str, str], detail_html: str) -> Optional[str]:
        candidates = (
            metas.get("eprints.doi", [])
            + metas.get("eprints.id_number", [])
            + metas.get("dc.identifier", [])
            + metas.get("citation_doi", [])
            + [tbl.get("doi", ""), tbl.get("id number", "")]
        )
        for cand in candidates:
            if not cand:
                continue
            m = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", cand)
            if m:
                return m.group(1).rstrip(".,;)")
        m_body = re.search(r"(?:doi\.org/|doi\s*[:\-]\s*)(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", detail_html, re.I)
        if m_body:
            return m_body.group(1).rstrip(".,;)")
        return None

    def _enrich_detail_in_page(self, page: Any, dto: SourceDTO, query: str = "") -> SourceDTO:
        """Membuka halaman detail EPrints untuk mengambil metadata lengkap:
        - Buku: Penulis/Editor, Tahun, Kota, Penerbit, Halaman, ISBN (tanpa PDF).
        - Jurnal & Tesis: Penulis, Tahun, DOI, Volume, Issue, Halaman, Venue, Abstrak, dan PDF."""
        try:
            page.goto(dto.url, wait_until="domcontentloaded", timeout=20000)
            detail_html = _safe_get_html(page, max_wait_sec=20)
            if "Just a moment" in detail_html:
                return dto

            metas: Dict[str, List[str]] = {}
            for m in re.finditer(r'<meta\s+name=["\']([^"\']+)["\']\s+content=["\']([^"\']*)["\']', detail_html, re.I):
                k = m.group(1).strip().lower()
                v = html.unescape(m.group(2)).strip()
                if v:
                    metas.setdefault(k, []).append(v)

            tbl = self._extract_eprints_table_fields(detail_html)

            # 1. Judul & Penulis / Editor
            if metas.get("eprints.title"):
                dto.title = metas["eprints.title"][0]
            if metas.get("eprints.creators_name"):
                dto.authors = self._parse_authors_str("; ".join(metas["eprints.creators_name"]))
            elif metas.get("eprints.editors_name"):
                dto.authors = self._parse_authors_str("; ".join(metas["eprints.editors_name"]))

            # 2. Tahun Terbit
            if metas.get("eprints.date"):
                m_y = re.search(r"(\d{4})", metas["eprints.date"][0])
                if m_y:
                    dto.year = int(m_y.group(1))

            # 3. Klasifikasi Jenis Dokumen dari Meta EPrints
            e_type = (metas.get("eprints.type") or [""])[0].lower()
            if e_type in ("book", "book_section", "monograph"):
                dto.type = "book"
            elif e_type in ("thesis", "dissertation"):
                dto.type = "thesis"
            elif e_type == "article":
                dto.type = "journal-article"

            # 4. Penerbit, Kota, Venue, Volume, Issue & Halaman
            pub = (metas.get("eprints.publisher") or [""])[0] or tbl.get("publisher") or tbl.get("penerbit") or ""
            if pub:
                dto.publisher = pub

            city = (
                (metas.get("eprints.place_of_pub") or [""])[0]
                or tbl.get("place of publication")
                or tbl.get("tempat terbit")
                or ""
            )
            if city:
                dto.city = city

            venue_val = (
                (metas.get("eprints.publication") or [""])[0]
                or (metas.get("citation_journal_title") or [""])[0]
                or (metas.get("eprints.series") or [""])[0]
                or tbl.get("journal or publication title")
                or tbl.get("publication")
                or ""
            )
            if venue_val:
                dto.venue = venue_val

            vol_val = (metas.get("eprints.volume") or [""])[0] or (metas.get("citation_volume") or [""])[0] or tbl.get("volume") or ""
            if vol_val:
                dto.volume = vol_val

            iss_val = (
                (metas.get("eprints.number") or [""])[0]
                or (metas.get("eprints.issue") or [""])[0]
                or (metas.get("citation_issue") or [""])[0]
                or tbl.get("number")
                or tbl.get("issue")
                or ""
            )
            if iss_val:
                dto.issue = iss_val

            fp = (metas.get("citation_firstpage") or [""])[0].strip()
            lp = (metas.get("citation_lastpage") or [""])[0].strip()
            cit_range = f"{fp}-{lp}" if (fp and lp and fp != lp) else fp

            pages_val = (
                (metas.get("eprints.pagerange") or [""])[0]
                or cit_range
                or (metas.get("eprints.pages") or [""])[0]
                or tbl.get("page range")
                or tbl.get("number of pages")
                or tbl.get("pages")
                or ""
            ).strip()

            # Cek pola "pp. 12-34" atau "hlm. 12-34" pada teks sitasi EPrints bila masih kosong
            if not pages_val or pages_val in ("0", "1"):
                m_pp = re.search(r"(?:pp\.|hlm\.|hal\.)\s*(\d+\s*[\-?]\s*\d+)", self._clean_html(detail_html), re.I)
                if m_pp:
                    pages_val = re.sub(r"\s+", "", m_pp.group(1))

            # Hindari angka halaman 0 atau 1 yang tidak valid pada katalog buku
            if dto.type == "book" and pages_val in ("0", "1"):
                pages_val = ""
            if pages_val and pages_val != "0":
                dto.pages = pages_val

            if metas.get("eprints.abstract"):
                dto.abstract = metas["eprints.abstract"][0]

            # 5. DOI (khususnya untuk Jurnal & Tesis)
            doi_val = self._extract_doi_from_sources(metas, tbl, detail_html)
            if doi_val:
                dto.doi = doi_val

            # 6. ISBN & Edisi (khususnya untuk Buku)
            isbn_raw = (
                (metas.get("eprints.isbn") or [""])[0]
                or tbl.get("isbn")
                or tbl.get("isbn/issn")
                or ""
            )
            if not isbn_raw:
                m_isbn = re.search(r"ISBN\s*[:\-]?\s*([0-9Xx\-]{10,17})", self._clean_html(detail_html))
                if m_isbn:
                    isbn_raw = m_isbn.group(1).strip()
            if isbn_raw:
                if hasattr(dto, "isbn"):
                    setattr(dto, "isbn", isbn_raw)
                dto.flags["isbn"] = isbn_raw

            edition_val = (metas.get("eprints.edition") or [""])[0] or tbl.get("edition") or tbl.get("edisi") or ""
            if edition_val:
                dto.flags["edition"] = edition_val

            # 7. Kebijakan PDF: Buku HANYA metadata (tanpa PDF); Jurnal & Tesis wajib ambil PDF
            if dto.type == "book":
                dto.oa_url = None
                dto.flags["open_access"] = False
                dto.flags["skip_pdf"] = True
            else:
                pdf_candidates = (
                    metas.get("citation_pdf_url", [])
                    + metas.get("eprints.document_url", [])
                )
                pdf_url = next((u for u in pdf_candidates if u.lower().endswith(".pdf")), "")
                if not pdf_url and pdf_candidates:
                    pdf_url = pdf_candidates[0]
                if not pdf_url:
                    all_pdfs = re.findall(r'href=["\'](https?://repo\.uinsatu\.ac\.id/\d+/\d+/[^"\']+\.pdf)["\']', detail_html, re.I)
                    if all_pdfs:
                        # Prioritaskan file fulltext/isi jika tersedia lebih dari satu berkas
                        full_match = next((p for p in all_pdfs if re.search(r"(full|isi|jurnal|artikel|bab)", p, re.I)), all_pdfs[0])
                        pdf_url = full_match
                if pdf_url:
                    dto.oa_url = pdf_url
                    dto.flags["open_access"] = True
                    if query:
                        try:
                            api_res = page.context.request.get(pdf_url, headers={"Referer": dto.url}, timeout=25000)
                            if api_res.ok:
                                matched_pg, matched_quote = self._extract_pdf_page_quote(api_res.body(), query)
                                if matched_pg:
                                    dto.flags["cited_page"] = matched_pg
                                    if not dto.pages:
                                        dto.pages = matched_pg
                                if matched_quote:
                                    dto.flags["cited_quote"] = matched_quote
                                    if not dto.abstract:
                                        dto.abstract = f"[Hlm. {matched_pg}] {matched_quote}"
                        except Exception:
                            pass
        except Exception:
            pass
        return dto

    def _scrape_via_playwright_sync(self, query: str, year_from: Optional[int], limit: int) -> List[SourceDTO]:
        """Menarik daftar buku (/view/doctype/book/) dan pencarian EPrints via CloakBrowser atau Playwright."""
        with _UINSATU_BROWSER_LOCK:
            return self._scrape_via_playwright_locked(query, year_from, limit)

    def _scrape_via_playwright_locked(self, query: str, year_from: Optional[int], limit: int) -> List[SourceDTO]:
        from backend.app.config import settings
        if not getattr(settings, "enable_browser_adapters", True):
            return []
        headless_mode = bool(getattr(settings, "browser_headless", False))
        results: List[SourceDTO] = []
        seen = set()
        q_tokens = [
            w for w in re.findall(r"[a-zA-Z0-9]{3,}", query.lower())
            if w not in {"dan", "yang", "dalam", "untuk", "pada"}
        ]
        os.makedirs(self.PROFILE_DIR, exist_ok=True)

        launch_args = ["--no-first-run", "--no-default-browser-check", "--window-position=100,100", "--window-size=1280,800"]
        pw_driver = None
        browser_obj = None
        context = None
        engine_name = "none"

        # 1. Coba CloakBrowser secara mandiri
        try:
            import cloakbrowser
            key = os.getenv("CLOAKBROWSER_LICENSE_KEY", "").strip()
            print("[RepoUinsatu] Memulai CloakBrowser...", flush=True)
            if hasattr(cloakbrowser, "launch_persistent_context"):
                context = cloakbrowser.launch_persistent_context(
                    user_data_dir=self.PROFILE_DIR,
                    headless=headless_mode,
                    humanize=True,
                    locale="id-ID",
                    viewport={"width": 1150, "height": 760},
                    license_key=key or None,
                    args=launch_args,
                )
                engine_name = "cloakbrowser_persistent"
            elif hasattr(cloakbrowser, "launch"):
                browser_obj = cloakbrowser.launch(
                    headless=headless_mode,
                    humanize=True,
                    license_key=key or None,
                    args=launch_args,
                )
                context = browser_obj.new_context(
                    locale="id-ID",
                    viewport={"width": 1150, "height": 760},
                )
                engine_name = "cloakbrowser"
        except Exception as cb_err:
            print(f"[RepoUinsatu CloakBrowser Fallback] {cb_err}", flush=True)

        # 2. Fallback ke Playwright standar jika CloakBrowser gagal
        if context is None:
            try:
                from playwright.sync_api import sync_playwright
                pw_driver = sync_playwright().start()
                context = pw_driver.chromium.launch_persistent_context(
                    user_data_dir=self.PROFILE_DIR,
                    headless=headless_mode,
                    locale="id-ID",
                    viewport={"width": 1150, "height": 760},
                    args=launch_args + ["--disable-blink-features=AutomationControlled"],
                    ignore_default_args=["--enable-automation"],
                )
                context.add_init_script(
                    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
                )
                engine_name = "playwright"
            except Exception as pw_err:
                print(f"[RepoUinsatu Playwright Error] {pw_err}", flush=True)
                if pw_driver:
                    pw_driver.stop()
                return []

        print(f"[RepoUinsatu] Browser aktif: {engine_name}", flush=True)

        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(self.BOOK_VIEW_URL, wait_until="domcontentloaded", timeout=40000)

            passed = False
            cf_title_tokens = ("just a moment", "attention required", "access denied", "verify you are human")
            cf_text_tokens = (
                "verify you are human",
                "checking your browser",
                "enable javascript and cookies to continue",
                "performing security verification",
                "needs to review the security of your connection",
            )
            eprints_markers = ("eprints", "ep_tm_", "ep_view", "uinsatu", "/view/doctype/", "/cgi/search")

            for attempt in range(60):
                try:
                    # Pastikan memakai tab aktif jika Cloudflare sempat redirect/buka tab
                    if context.pages and page.is_closed():
                        page = context.pages[-1]
                    title = (page.title() or "").strip()
                    title_low = title.lower()
                    html_now = _safe_get_html(page, max_wait_sec=6) or ""
                    lower_html = html_now.lower()

                    # Hapus <script> dan <style> agar script '/cdn-cgi/challenge-platform/' tidak memicu false-positive
                    no_script = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", lower_html, flags=re.IGNORECASE | re.DOTALL)
                    visible_text = re.sub(r"<[^>]+>", " ", no_script)
                    visible_text = re.sub(r"\s+", " ", visible_text).strip()

                    is_cf_title = any(tok in title_low for tok in cf_title_tokens)
                    is_cf_body = any(tok in visible_text for tok in cf_text_tokens)
                    has_eprints = any(m in lower_html for m in eprints_markers)

                    if not is_cf_title and not is_cf_body and (has_eprints or len(visible_text) > 250):
                        passed = True
                        print(f"[RepoUinsatu] Verifikasi lolos (title='{title[:60]}'), melanjutkan pengambilan data...", flush=True)
                        break

                    if attempt % 5 == 0:
                        print(f"[RepoUinsatu] Menunggu verifikasi Cloudflare... ({attempt + 1}/60 | title='{title[:50]}')", flush=True)
                except Exception:
                    pass
                page.wait_for_timeout(1500)

            if not passed:
                print("[RepoUinsatu] Waktu tunggu verifikasi habis sebelum halaman repositori terbuka.", flush=True)

            if passed:
                min_yr = max(int(year_from), 2018) if year_from else 2020
                book_candidates: List[SourceDTO] = []
                for yr in range(2026, min_yr - 1, -1):
                    try:
                        page.goto(f"{self.BOOK_VIEW_URL}{yr}.html", wait_until="domcontentloaded", timeout=20000)
                        yr_title = (page.title() or "").lower()
                        if any(tok in yr_title for tok in cf_title_tokens):
                            break
                        yr_html = _safe_get_html(page, max_wait_sec=15)
                        book_candidates.extend(
                            self._parse_eprints_list_html(yr_html, q_tokens, year_from, seen, force_type="book")
                        )
                        if len(book_candidates) >= 6:
                            break
                    except Exception as yr_err:
                        print(f"[RepoUinsatu] Lewati tahun {yr}: {yr_err}", flush=True)

                for b_dto in book_candidates[:6]:
                    results.append(self._enrich_detail_in_page(page, b_dto, query))

                try:
                    search_url = f"{self.BASE_URL}/cgi/search/simple?{urlencode({'q': query, '_action_search': 'Search'})}"
                    page.goto(search_url, wait_until="domcontentloaded", timeout=25000)
                    s_title = (page.title() or "").lower()
                    s_html = _safe_get_html(page, max_wait_sec=20)
                    if not any(tok in s_title for tok in cf_title_tokens):
                        found_s = self._parse_eprints_list_html(s_html, [], year_from, seen)
                        for s_dto in found_s[:5]:
                            results.append(self._enrich_detail_in_page(page, s_dto, query))
                except Exception as s_err:
                    print(f"[RepoUinsatu] Error pencarian simple: {s_err}", flush=True)

                print(f"[RepoUinsatu] Pengambilan data selesai: {len(results)} item.", flush=True)
        except Exception as e:
            print(f"[RepoUinsatu Scrape Error] {e}", flush=True)
        finally:
            try:
                if context:
                    context.close()
            except Exception:
                pass
            try:
                if browser_obj:
                    browser_obj.close()
            except Exception:
                pass
            try:
                if pw_driver:
                    pw_driver.stop()
            except Exception:
                pass

        return results[:limit]

    def _parse_work(self, work: Dict[str, Any]) -> Optional[SourceDTO]:
        if not isinstance(work, dict):
            return None
        title = re.sub(r"\s+", " ", (work.get("title") or "")).strip()
        if not title:
            return None

        doi = work.get("doi")
        authors: List[AuthorDTO] = []
        for au in work.get("authorships", []):
            name = ((au or {}).get("author") or {}).get("display_name", "").strip()
            if not name:
                continue
            parts = name.split(" ")
            authors.append(
                AuthorDTO(given=parts[0], family=" ".join(parts[1:]))
                if len(parts) > 1
                else AuthorDTO(family=name)
            )

        abstract = ""
        inv = work.get("abstract_inverted_index")
        if isinstance(inv, dict):
            pos_words = [(p, w) for w, ps in inv.items() if ps for p in ps]
            pos_words.sort(key=lambda x: x[0])
            abstract = " ".join(w for _, w in pos_words)

        loc = work.get("primary_location") or {}
        src_info = loc.get("source") or {}
        landing = loc.get("landing_page_url") or ""
        oa_pdf = loc.get("pdf_url") or (work.get("open_access") or {}).get("oa_url")

        repo_landing = ""
        for l_item in (work.get("locations") or []):
            l_url = (l_item or {}).get("landing_page_url") or ""
            p_url = (l_item or {}).get("pdf_url") or ""
            if "repo.uinsatu.ac.id" in l_url.lower() or "repo.uinsatu.ac.id" in p_url.lower():
                repo_landing = l_url or p_url
                if p_url and not oa_pdf:
                    oa_pdf = p_url
                break

        final_landing = repo_landing or landing
        venue = src_info.get("display_name") or "Repositori & Jurnal UIN SATU Tulungagung"
        host_org = src_info.get("host_organization_name") or "UIN Sayyid Ali Rahmatullah Tulungagung"

        bib = work.get("biblio") or {}
        fp, lp = (bib.get("first_page") or "").strip(), (bib.get("last_page") or "").strip()
        pages_str = f"{fp}-{lp}" if (fp and lp and fp != lp) else (fp or lp or None)

        doc_type = self._classify_doc_type(work.get("type") or "", title, final_landing, venue)

        return SourceDTO(
            doi=doi.replace("https://doi.org/", "") if doi else None,
            title=title,
            authors=authors,
            year=work.get("publication_year"),
            type=doc_type,
            venue=venue,
            volume=bib.get("volume"),
            issue=bib.get("issue"),
            pages=pages_str,
            publisher=host_org,
            city="Tulungagung",
            url=(final_landing or doi) if doc_type == "book" else (oa_pdf or final_landing or doi),
            oa_url=None if doc_type == "book" else oa_pdf,
            abstract=abstract,
            cited_by_count=int(work.get("cited_by_count") or 0),
            language="id",
            origin_db="repo_uinsatu",
            external_id=work.get("id"),
            flags={
                "open_access": bool(oa_pdf),
                "institution": "UIN Sayyid Ali Rahmatullah Tulungagung",
                "doctype_mapped": doc_type,
            },
        )

    async def _fetch_openalex(self, client: httpx.AsyncClient, query: str, filters: List[str], per_page: int) -> List[Dict[str, Any]]:
        params = {
            "filter": ",".join(filters),
            "per_page": per_page,
            "mailto": "skripsiku.research@gmail.com",
        }
        if query:
            params["search"] = query
        try:
            res = await client.get("https://api.openalex.org/works", params=params)
            if res.status_code == 200:
                return res.json().get("results", []) or []
        except Exception as e:
            print(f"Repo UIN SATU fetch error: {e}")
        return []

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 15,
    ) -> List[SourceDTO]:
        if not query or not query.strip():
            return []

        q_clean = query.strip()
        base_filters = ["raw_affiliation_strings.search:Tulungagung"]
        if year_from:
            base_filters.append(f"from_publication_date:{int(year_from)}-01-01")

        only_thesis_filters = base_filters + ["type:dissertation"]
        half_limit = max(8, min(int(limit or 15), 25))

        loop = asyncio.get_running_loop()
        direct_task = loop.run_in_executor(
            None, self._scrape_via_playwright_sync, q_clean, year_from, half_limit
        )

        headers = {"User-Agent": "SkripsiKu/1.0 (mailto:skripsiku.research@gmail.com)"}
        async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
            direct_items, general_works, thesis_works = await asyncio.gather(
                direct_task,
                self._fetch_openalex(client, q_clean, base_filters, half_limit),
                self._fetch_openalex(client, q_clean, only_thesis_filters, 5),
            )

        results: List[SourceDTO] = []
        seen_titles = set()

        for d_dto in direct_items:
            key = d_dto.title.lower()
            if key not in seen_titles:
                seen_titles.add(key)
                results.append(d_dto)

        max_len = max(len(general_works), len(thesis_works))
        interleaved: List[Dict[str, Any]] = []
        for idx in range(max_len):
            if idx < len(thesis_works):
                interleaved.append(thesis_works[idx])
            if idx < len(general_works):
                interleaved.append(general_works[idx])

        for work in interleaved:
            dto = self._parse_work(work)
            if not dto:
                continue
            key = dto.title.lower()
            if key in seen_titles:
                continue
            seen_titles.add(key)
            results.append(dto)
            if len(results) >= max(int(limit or 15), 15):
                break

        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
