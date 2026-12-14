import asyncio
from backend.app.sources.legal_expander import expand_legal_concepts, expand_legal_concepts_ai
import re
import httpx
from bs4 import BeautifulSoup
from typing import List, Optional, Dict
from backend.app.sources.base import SourceDTO, AuthorDTO

STOPWORDS_REG = {
    "dan", "atau", "yang", "di", "ke", "dari", "untuk", "pada", "dalam", "dengan",
    "tentang", "terhadap", "analisis", "studi", "tinjauan", "pengaruh", "implementasi",
    "perspektif", "menurut", "berdasarkan", "kasus", "kabupaten", "kota", "tahun",
    "upaya", "peran", "strategi", "efektivitas", "pelaksanaan", "penerapan",
    "undang", "peraturan", "hukum", "islam", "indonesia", "nasional",
    "tingkat", "barang", "sektor", "faktor", "variabel", "dampak", "hubungan",
}

# Kamus padanan istilah ekonomi/keuangan/bisnis ke terminologi judul UU Indonesia di JDIH BPK
ECON_TO_LEGAL_TERMS: Dict[str, List[str]] = {
    "profitabilitas": ["perbankan", "perseroan terbatas", "sektor keuangan"],
    "likuiditas": ["perbankan", "bank indonesia", "sektor keuangan"],
    "suku bunga": ["perbankan", "bank indonesia", "sektor keuangan"],
    "bunga": ["perbankan", "bank indonesia"],
    "kredit": ["perbankan", "jaminan fidusia"],
    "pembiayaan": ["perbankan syariah", "sektor keuangan"],
    "inflasi": ["bank indonesia", "pangan", "perdagangan"],
    "pangan": ["pangan", "perdagangan", "perlindungan konsumen"],
    "sembako": ["pangan", "perdagangan"],
    "beras": ["pangan", "perdagangan"],
    "pertanian": ["pangan", "perlindungan petani"],
    "harga": ["perdagangan", "pangan", "perlindungan konsumen"],
    "konsumen": ["perlindungan konsumen"],
    "pajak": ["perpajakan", "pajak penghasilan", "pajak pertambahan nilai"],
    "hukum ekonomi syariah": ["perbankan syariah", "jaminan produk halal", "surat berharga syariah negara", "pengelolaan zakat", "wakaf", "asuransi syariah"],
    "ekonomi syariah": ["perbankan syariah", "jaminan produk halal", "surat berharga syariah negara", "pengelolaan zakat", "wakaf"],
    "syariah": ["perbankan syariah", "surat berharga syariah negara", "jaminan produk halal"],
    "perbankan syariah": ["perbankan syariah"],
    "akad": ["perbankan syariah", "sektor keuangan"],
    "riba": ["perbankan syariah", "sektor keuangan"],
    "gadai": ["jaminan fidusia", "perbankan syariah"],
    "jual beli": ["perdagangan", "perlindungan konsumen", "informasi dan transaksi elektronik"],
    "e-commerce": ["perdagangan", "informasi dan transaksi elektronik", "perlindungan konsumen"],
    "transaksi elektronik": ["informasi dan transaksi elektronik", "perlindungan konsumen"],
    "wakaf": ["wakaf"],
    "zakat": ["pengelolaan zakat"],
    "halal": ["jaminan produk halal"],
    "investasi": ["penanaman modal", "pasar modal"],
    "saham": ["pasar modal", "perseroan terbatas"],
    "asuransi": ["perasuransian", "sektor keuangan"],
    "koperasi": ["perkoperasian"],
    "umkm": ["usaha mikro", "cipta kerja"],
}


class JdihBpkAdapter:
    name: str = "JDIH BPK RI (Peraturan Perundang-undangan)"
    enabled: bool = True

    @staticmethod
    def _extract_year(text: str) -> Optional[int]:
        if not text:
            return None
        m = re.search(r"Tahun\s+(19\d{2}|20\d{2})", text, re.IGNORECASE)
        if m:
            return int(m.group(1))
        m2 = re.search(r"\b(19\d{2}|20\d{2})\b", text)
        return int(m2.group(1)) if m2 else None

    @staticmethod
    def _build_bpk_keywords(query: str) -> List[str]:
        expanded = expand_legal_concepts(query)
        if expanded:
            return expanded[:6]
        clean = re.sub(r"\s+", " ", (query or "")).strip().lower()
        if not clean:
            return []

        raw_words = [w for w in re.findall(r"[a-zA-Z0-9]{3,}", clean)]
        specific_terms: List[str] = []
        for w in raw_words:
            if w not in STOPWORDS_REG and w not in specific_terms:
                specific_terms.append(w)

        candidates: List[str] = []

        def add_cand(term: str):
            t = term.strip().lower()
            if t and t not in candidates:
                candidates.append(t)

        # 1. Coba frasa 2 kata spesifik jika ada (misal: "suku bunga", "barang pangan")
        if "suku bunga" in clean:
            add_cand("suku bunga")
        for i in range(len(specific_terms) - 1):
            add_cand(f"{specific_terms[i]} {specific_terms[i+1]}")

        # 2. Masukkan setiap kata substansi secara terpisah (termasuk kata di akhir seperti "pangan")
        for term in specific_terms:
            add_cand(term)

        # 3. Terjemahkan istilah rasio/ekonomi (profitabilitas, likuiditas, suku bunga, pangan) ke istilah hukum UU
        for phrase, legal_list in ECON_TO_LEGAL_TERMS.items():
            if phrase in clean or phrase in specific_terms:
                for legal_kw in legal_list:
                    add_cand(legal_kw)

        return candidates[:8]

    async def _fetch_bpk_page(self, client: httpx.AsyncClient, kw: str, jenis: Optional[str] = None) -> List[SourceDTO]:
        url = "https://peraturan.bpk.go.id/Search"
        q_params = {"keywords": kw}
        if jenis:
            q_params["jenis"] = jenis
        res = await client.get(url, params=q_params)
        if res.status_code != 200:
            return []

        soup = BeautifulSoup(res.text, "html.parser")
        grouped: Dict[str, Dict[str, str]] = {}
        order_hrefs: List[str] = []

        for a in soup.select("a[href*='/Details/']"):
            href = (a.get("href") or "").strip()
            txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
            if not href or not txt or len(txt) < 3:
                continue
            if txt.lower() in ("abstrak", "unduh", "download", "detail", "selengkapnya"):
                continue

            if href not in grouped:
                grouped[href] = {"num": "", "about": "", "status": ""}
                order_hrefs.append(href)

            is_reg_num = bool(
                re.search(
                    r"\b(UU|Undang[-\s]?[Uu]ndang|PERPU|Perppu|PP|Peraturan Pemerintah|PERPRES|Peraturan Presiden|PERMEN|Peraturan Menteri|PERDA|Peraturan Daerah|TAP MPR|UUD)\b",
                    txt,
                    re.IGNORECASE,
                )
                and re.search(r"\b(No\.?|Nomor)\b", txt, re.IGNORECASE)
            )
            if is_reg_num:
                grouped[href]["num"] = txt
            elif not grouped[href]["about"]:
                grouped[href]["about"] = txt

            parent_li = a.find_parent("li")
            if parent_li:
                full_li = re.sub(r"\s+", " ", parent_li.get_text(" ", strip=True)).strip()
                if "tentang " in full_li.lower() and not grouped[href]["about"]:
                    parts = re.split(r"\btentang\b", full_li, maxsplit=1, flags=re.IGNORECASE)
                    if len(parts) > 1:
                        grouped[href]["about"] = parts[1].strip()
            else:
                card_box = a.find_parent("div", class_=re.compile(r"row|card"))
                if card_box:
                    status_el = card_box.select_one(".text-muted")
                    if status_el and not grouped[href]["status"]:
                        grouped[href]["status"] = re.sub(r"\s+", " ", status_el.get_text(" ", strip=True)).strip()

        parsed: List[SourceDTO] = []
        for href in order_hrefs:
            info = grouped[href]
            reg_num = info["num"]
            reg_about = info["about"]
            if not reg_num and not reg_about:
                continue

            if reg_num and reg_about:
                if reg_about.lower().startswith("tentang "):
                    full_title = f"{reg_num} {reg_about}"
                else:
                    full_title = f"{reg_num} tentang {reg_about}"
            else:
                full_title = reg_num or reg_about

            year = self._extract_year(full_title) or self._extract_year(href)
            full_url = f"https://peraturan.bpk.go.id{href}" if href.startswith("/") else href
            status_note = info["status"] or "JDIH BPK RI - Peraturan Perundang-undangan (Lama & Terbaru)"

            parsed.append(
                SourceDTO(
                    title=full_title,
                    authors=[AuthorDTO(family="Republik Indonesia")],
                    year=year,
                    type="statute",
                    venue="Lembaran Negara Republik Indonesia",
                    publisher="Sekretariat Negara / JDIH BPK RI",
                    city="Jakarta",
                    url=full_url,
                    oa_url=full_url,
                    abstract=f"{full_title}. Kata kunci terkait: {kw}. ({status_note})",
                    language="id",
                    origin_db="jdih_bpk",
                    external_id=href,
                    flags={
                        "open_access": True,
                        "is_regulation": True,
                        "code_number": reg_num or full_title,
                        "matched_legal_topic": kw,
                    },
                )
            )
        return parsed

    @staticmethod
    def _hierarchy_rank(title: str) -> int:
        """Peringkat hierarki peraturan Indonesia (angka kecil = urutan lebih atas)."""
        t = (title or "").lower()
        if re.search(r"\b(uud|undang-undang dasar|tap mpr)\b", t):
            return 0
        if re.search(r"\b(uu|undang[-\s]?undang|perpu|perppu)\b", t) and not re.search(r"\b(perda|peraturan daerah|bupati|walikota|wali kota|gubernur)\b", t):
            return 1
        if re.search(r"\b(pp|peraturan pemerintah)\b", t) and "daerah" not in t:
            return 2
        if re.search(r"\b(perpres|peraturan presiden)\b", t):
            return 3
        if re.search(r"\b(permen|peraturan menteri|pojk|pbi|peraturan bank indonesia)\b", t):
            return 4
        if re.search(r"\b(perda|peraturan daerah|pergub|perbup|perwali|bupati|walikota|wali kota)\b", t):
            return 5
        return 6

    def _scrape_bpk_via_browser(self, kw_list: List[str]) -> List[SourceDTO]:
        """Cadangan jika koneksi httpx ke peraturan.bpk.go.id mengalami gangguan DNS/blokir."""
        import os
        from backend.app.config import settings
        from backend.app.sources.repo_uinsatu import _UINSATU_BROWSER_LOCK
        if not getattr(settings, "enable_browser_adapters", True):
            return []
        headless_mode = bool(getattr(settings, "browser_headless", False))
        with _UINSATU_BROWSER_LOCK:
            out: List[SourceDTO] = []
            seen = set()
            profile_dir = os.path.join("data", "pw_uinsatu_profile")
            os.makedirs(profile_dir, exist_ok=True)
            ctx = None
            try:
                import cloakbrowser
                key = os.getenv("CLOAKBROWSER_LICENSE_KEY", "").strip()
                if hasattr(cloakbrowser, "launch_persistent_context"):
                    ctx = cloakbrowser.launch_persistent_context(
                        user_data_dir=profile_dir,
                        headless=headless_mode,
                        humanize=True,
                        locale="id-ID",
                        license_key=key or None,
                        args=["--no-first-run", "--no-default-browser-check"],
                    )
            except Exception:
                ctx = None

            if ctx is None:
                return []

            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                for kw in kw_list[:3]:
                    page.goto(f"https://peraturan.bpk.go.id/Search?keywords={kw}&jenis=1", wait_until="domcontentloaded", timeout=25000)
                    page.wait_for_timeout(1200)
                    soup = BeautifulSoup(page.content(), "html.parser")
                    for a in soup.select("a[href*='/Details/']"):
                        href = (a.get("href") or "").strip()
                        txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                        if not href or len(txt) < 6 or href in seen or txt.lower() in ("abstrak", "unduh", "download", "detail"):
                            continue
                        seen.add(href)
                        full_url = f"https://peraturan.bpk.go.id{href}" if href.startswith("/") else href
                        yr = self._extract_year(txt) or self._extract_year(href)
                        out.append(
                            SourceDTO(
                                title=txt,
                                authors=[AuthorDTO(family="Republik Indonesia")],
                                year=yr,
                                type="statute",
                                venue="Lembaran Negara Republik Indonesia",
                                publisher="Sekretariat Negara / JDIH BPK RI",
                                city="Jakarta",
                                url=full_url,
                                oa_url=full_url,
                                abstract=f"{txt}. Kata kunci terkait: {kw}.",
                                language="id",
                                origin_db="jdih_bpk",
                                external_id=href,
                                flags={"open_access": True, "is_regulation": True, "matched_legal_topic": kw},
                            )
                        )
            except Exception:
                pass
            finally:
                try:
                    ctx.close()
                except Exception:
                    pass
            return out

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 25,
    ) -> List[SourceDTO]:
        # Jika SourceManager sudah mengirim daftar frasa hasil ekspansi ("a | b | c"),
        # langsung pecah tanpa memicu panggilan AI dobel di dalam timeout 12 detik.
        if "|" in (query or ""):
            kw_list = [re.sub(r"\s+", " ", part).strip() for part in query.split("|") if part and part.strip()]
        else:
            kw_list = self._build_bpk_keywords(query)
            if not kw_list:
                kw_list = await expand_legal_concepts_ai(query)
        if not kw_list:
            return []

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

        national_pool: List[SourceDTO] = []
        regional_pool: List[SourceDTO] = []
        seen_urls = set()

        want_regional = bool(re.search(r"\b(perda|peraturan daerah|pergub|perbup|perwali|kabupaten|kota|provinsi)\b", (query or "").lower()))
        is_waris_query = bool(re.search(r"\b(waris|kewarisan|ahli waris)\b", (query or "").lower()))

        def classify_and_store(batch: List[SourceDTO]):
            for item in batch:
                if not item.url or item.url in seen_urls:
                    continue
                t_low = (item.title or "").lower()
                if is_waris_query and any(bad in t_low for bad in ("warisan budaya", "cagar budaya", "takbenda", "bea perolehan hak atas tanah")):
                    continue
                seen_urls.add(item.url)
                rank = self._hierarchy_rank(item.title)
                if rank <= 4:
                    national_pool.append(item)
                elif want_regional:
                    regional_pool.append(item)

        limits_cfg = httpx.Limits(max_connections=6, max_keepalive_connections=4)
        bpk_sem = asyncio.Semaphore(4)

        async def _fetch_kw(client: httpx.AsyncClient, kw: str) -> List[SourceDTO]:
            async with bpk_sem:
                for attempt in range(2):
                    try:
                        return await self._fetch_bpk_page(client, kw, jenis=None)
                    except Exception as e:
                        if attempt == 0:
                            await asyncio.sleep(0.35)
                        else:
                            print(f"JDIH BPK error ({kw}): {e}")
            return []

        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=headers, limits=limits_cfg) as client:
            batches = await asyncio.gather(*[_fetch_kw(client, kw) for kw in kw_list[:4]], return_exceptions=True)
            for b in batches:
                if isinstance(b, list):
                    classify_and_store(b)

        if not national_pool and not regional_pool:
            fallback_items = await asyncio.to_thread(self._scrape_bpk_via_browser, kw_list)
            classify_and_store(fallback_items)

        national_pool.sort(key=lambda x: (self._hierarchy_rank(x.title), -(x.year or 0)))
        regional_pool.sort(key=lambda x: (self._hierarchy_rank(x.title), -(x.year or 0)))

        nat_quota = max(1, int(round(limit * 0.90)))
        reg_quota = max(1, limit - nat_quota)

        selected_nat = national_pool[:nat_quota]
        selected_reg = regional_pool[:reg_quota]
        combined = selected_nat + selected_reg
        if len(combined) < limit:
            rem = national_pool[nat_quota:] + regional_pool[reg_quota:]
            combined.extend(rem[: (limit - len(combined))])

        return combined[:limit]

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
