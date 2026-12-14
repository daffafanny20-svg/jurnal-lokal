import asyncio
import re
import httpx
from typing import List, Optional, Any, Tuple
from rapidfuzz import fuzz
from backend.app.sources.base import SourceDTO, AuthorDTO


class ArchiveOrgAdapter:
    name: str = "Internet Archive (Open Texts & Books)"
    enabled: bool = True

    _NOISE_ENTITIES = {
        "internet archive",
        "archive.org",
        "unknown",
        "anonim",
        "anonymous",
        "digitizing sponsor",
        "contributor",
        "s.n.",
        "[s.n.]",
        "n.p.",
        "none",
        "null",
        "user",
        "admin",
    }

    @classmethod
    def _is_noise(cls, val: str) -> bool:
        low = re.sub(r"\s+", " ", (val or "")).strip(" .,:;[]()").lower()
        if not low or len(low) < 2:
            return True
        if low in cls._NOISE_ENTITIES:
            return True
        if low.startswith(("digitized by", "uploaded by", "scanned by", "http://", "https://")):
            return True
        return False

    @classmethod
    def _parse_author_list(cls, raw_val: Any) -> List[AuthorDTO]:
        if isinstance(raw_val, str):
            candidates = [x.strip() for x in re.split(r";|\band\b|\bdan\b", raw_val) if x.strip()]
        elif isinstance(raw_val, list):
            candidates = [str(x).strip() for x in raw_val if str(x).strip()]
        else:
            candidates = []

        authors: List[AuthorDTO] = []
        seen = set()
        for name in candidates:
            clean = re.sub(r"\s+", " ", name).strip(" ,.;")
            if cls._is_noise(clean) or clean.lower() in seen:
                continue
            seen.add(clean.lower())
            if "," in clean:
                fam, giv = [p.strip() for p in clean.split(",", 1)]
                authors.append(AuthorDTO(given=giv, family=fam))
            else:
                parts = clean.split(" ")
                if len(parts) > 1:
                    authors.append(AuthorDTO(given=parts[0], family=" ".join(parts[1:])))
                else:
                    authors.append(AuthorDTO(family=clean))
        return authors

    @staticmethod
    def _clean_title_and_author(raw_title: str, authors: List[AuthorDTO]) -> Tuple[str, List[AuthorDTO]]:
        title = re.sub(r"\s+", " ", (raw_title or "")).strip()

        # 1. Jika creator kosong dan judul berpola "Nama Penulis - Judul Buku"
        if not authors and " - " in title:
            left_part, right_part = title.split(" - ", 1)
            words_left = left_part.strip().split()
            if 2 <= len(words_left) <= 4 and len(right_part.strip()) >= 8 and not any(ch.isdigit() for ch in left_part):
                authors = ArchiveOrgAdapter._parse_author_list(left_part.strip())
                title = right_part.strip()

        # 2. Hapus pengulangan nama penulis di awal atau akhir judul (misal: "Nama - Judul Nama")
        for au in authors:
            full_au = f"{au.given or ''} {au.family or ''}".strip()
            if len(full_au) >= 4:
                title = re.sub(rf"^{re.escape(full_au)}\s*[-??:]\s*", "", title, flags=re.IGNORECASE).strip()
                title = re.sub(rf"\s*[-??:(]?\s*{re.escape(full_au)}\)?$", "", title, flags=re.IGNORECASE).strip()

        return title, authors

    @classmethod
    def _extract_real_publisher(cls, meta: dict, abstract: str, author_names_lower: set) -> Optional[str]:
        for field in ("publisher", "journal", "series", "imprint"):
            raw = meta.get(field)
            cands = raw if isinstance(raw, list) else ([raw] if raw else [])
            for val in cands:
                s = re.sub(r"\s+", " ", str(val or "")).strip()
                if field == "imprint" and ":" in s:
                    s = s.split(":", 1)[1].strip()
                s = re.sub(r",?\s*(18|19|20)\d{2}\s*\.?$", "", s).strip(" ,.;:[]")
                if not cls._is_noise(s) and s.lower() not in author_names_lower:
                    return s

        if abstract:
            m = re.search(
                r"(?:penerbit|published\s+by|publisher|diterbitkan\s+oleh)\s*[:\-]\s*([^\n.;|]{3,80})",
                abstract,
                flags=re.IGNORECASE,
            )
            if m:
                cand = re.sub(r"\s+", " ", m.group(1)).strip(" ,.;:[]")
                if not cls._is_noise(cand) and cand.lower() not in author_names_lower:
                    return cand

        contrib_raw = meta.get("contributor")
        c_list = contrib_raw if isinstance(contrib_raw, list) else ([contrib_raw] if contrib_raw else [])
        for c in c_list:
            clean_c = re.sub(r"\s+", " ", str(c or "")).strip(" ,.;:[]")
            if not cls._is_noise(clean_c) and clean_c.lower() not in author_names_lower:
                return clean_c

        return None

    @staticmethod
    def _extract_original_year(meta: dict) -> Optional[int]:
        for field in ("year", "date"):
            val: Any = meta.get(field)
            if isinstance(val, list) and val:
                val = val[0]
            if val is None:
                continue
            m = re.search(r"\b(18\d{2}|19\d{2}|20\d{2})\b", str(val))
            if m:
                yr = int(m.group(1))
                if 1800 <= yr <= 2030:
                    return yr
        return None

    async def _enrich_item_metadata(self, client: httpx.AsyncClient, ident: str, doc: dict) -> dict:
        if doc.get("publisher") and doc.get("creator"):
            return doc
        try:
            res = await client.get(f"https://archive.org/metadata/{ident}", timeout=8.0)
            if res.status_code == 200:
                payload = res.json()
                full_meta = payload.get("metadata") or {}
                if isinstance(full_meta, dict):
                    merged = dict(doc)
                    for k, v in full_meta.items():
                        if v and not merged.get(k):
                            merged[k] = v
                    # Simpan nama file _djvu.txt bila tersedia untuk ekstraksi halaman hak cipta
                    for f_obj in payload.get("files") or []:
                        fname = (f_obj or {}).get("name") or ""
                        if fname.endswith("_djvu.txt"):
                            merged["_djvu_txt_name"] = fname
                            break
                    return merged
        except Exception:
            pass
        return doc

    async def _lookup_publisher_external(
        self,
        client: httpx.AsyncClient,
        ident: str,
        djvu_name: Optional[str],
        clean_title: str,
        authors: List[AuthorDTO],
    ) -> Tuple[Optional[str], Optional[int], Optional[str], Optional[str]]:
        """
        Memulihkan penerbit asli, tahun terbit asli, DOI, dan jenis karya (book vs journal-article)
        dari Google Books (fleksibel), Crossref, OpenAlex, serta 16 KB pertama teks OCR (_djvu.txt).
        """
        author_hint = f"{authors[0].given or ''} {authors[0].family or ''}".strip() if authors else ""
        search_title = re.sub(r"^[A-Z0-9\s]{2,20}\b(19|20)\d{2}\b\s*\d+[-?]\d+\s*", "", clean_title).strip() or clean_title
        # Bersihkan embel-embel "- 2016" di akhir judul
        search_title = re.sub(r"\s*[-??]\s*(19|20)\d{2}$", "", search_title).strip()

        # 1. Google Books API (kueri fleksibel tanpa tanda kutip + verifikasi kemiripan judul)
        try:
            gb_q = f"{search_title} {author_hint}".strip()
            r_gb = await client.get(
                "https://www.googleapis.com/books/v1/volumes",
                params={"q": gb_q, "maxResults": 4},
                timeout=7.0,
            )
            if r_gb.status_code == 200:
                for item in r_gb.json().get("items") or []:
                    vi = item.get("volumeInfo") or {}
                    cand_title = vi.get("title") or ""
                    cand_pub = (vi.get("publisher") or "").strip()
                    if cand_pub and not self._is_noise(cand_pub) and fuzz.token_set_ratio(search_title.lower(), cand_title.lower()) >= 75:
                        ym = re.search(r"(18\d{2}|19\d{2}|20\d{2})", str(vi.get("publishedDate") or ""))
                        yr = int(ym.group(1)) if ym else None
                        return cand_pub, yr, None, "book"
        except Exception:
            pass

        # 2. Crossref REST API (sangat kuat untuk jurnal OJS/SINTA & bab buku Indonesia)
        try:
            cr_q = f"{search_title} {author_hint}".strip()
            r_cr = await client.get(
                "https://api.crossref.org/works",
                params={"query.bibliographic": cr_q, "rows": 3, "mailto": "skripsiku.research@gmail.com"},
                timeout=7.0,
            )
            if r_cr.status_code == 200:
                for item in ((r_cr.json().get("message") or {}).get("items")) or []:
                    titles = item.get("title") or []
                    cand_title = titles[0] if titles else ""
                    if cand_title and fuzz.token_set_ratio(search_title.lower(), cand_title.lower()) >= 78:
                        containers = item.get("container-title") or []
                        venue = (containers[0] if containers else (item.get("publisher") or "")).strip()
                        if venue and not self._is_noise(venue):
                            cr_type = (item.get("type") or "").lower()
                            wtype = "book" if "book" in cr_type else "journal-article"
                            issued = ((item.get("issued") or {}).get("date-parts") or [[None]])[0]
                            yr = int(issued[0]) if issued and issued[0] else None
                            return venue, yr, item.get("DOI"), wtype
        except Exception:
            pass

        # 3. OpenAlex Polite Pool
        try:
            r_oa = await client.get(
                "https://api.openalex.org/works",
                params={"search": search_title, "per_page": 3, "mailto": "skripsiku.research@gmail.com"},
                timeout=7.0,
            )
            if r_oa.status_code == 200:
                for work in r_oa.json().get("results") or []:
                    cand_title = work.get("title") or ""
                    if fuzz.token_set_ratio(search_title.lower(), cand_title.lower()) >= 78:
                        loc = work.get("primary_location") or {}
                        venue = ((loc.get("source") or {}).get("display_name") or "").strip()
                        if venue and not self._is_noise(venue):
                            doi_raw = work.get("doi") or ""
                            clean_doi = doi_raw.replace("https://doi.org/", "") if doi_raw else None
                            wtype = "book" if work.get("type") == "book" else "journal-article"
                            return venue, work.get("publication_year"), clean_doi, wtype
        except Exception:
            pass

        # 4. Pindai 16 KB pertama file teks OCR (_djvu.txt) untuk halaman hak cipta / afiliasi kampus
        txt_file = djvu_name or f"{ident}_djvu.txt"
        try:
            r_txt = await client.get(
                f"https://archive.org/download/{ident}/{txt_file}",
                headers={"Range": "bytes=0-16384"},
                timeout=8.0,
            )
            if r_txt.status_code in (200, 206):
                head_txt = r_txt.text[:16384]
                m_pub = re.search(
                    r"(?:Penerbit|Diterbitkan\s+oleh|Publisher)\s*[:\-]\s*([A-Z][^\n\r]{2,65})",
                    head_txt,
                    flags=re.IGNORECASE,
                )
                if m_pub:
                    pub_found = re.sub(r"\s+", " ", m_pub.group(1)).strip(" ,.;:[]")
                    if not self._is_noise(pub_found):
                        return pub_found, None, None, None

                m_press = re.search(
                    r"\b((?:PT\.?|CV\.?)\s+[A-Z][A-Za-z0-9\s.&]{2,45}|[A-Z][A-Za-z\s]{2,35}\s+(?:Press|Pustaka|Grafika|Publishing|Publisher))\b",
                    head_txt,
                )
                if m_press:
                    press_found = re.sub(r"\s+", " ", m_press.group(1)).strip(" ,.;:[]")
                    if not self._is_noise(press_found):
                        return press_found, None, None, "book"

                m_jrn = re.search(r"\b(Jurnal\s+[A-Z][A-Za-z\s]{3,55})\b", head_txt)
                if m_jrn:
                    return re.sub(r"\s+", " ", m_jrn.group(1)).strip(), None, None, "journal-article"

                m_univ = re.search(
                    r"\b((?:Universitas|UIN|IAIN|STAIN|Sekolah Tinggi Ilmu Hukum)\s+[A-Z][A-Za-z\s]{3,50})\b",
                    head_txt,
                )
                if m_univ:
                    return re.sub(r"\s+", " ", m_univ.group(1)).strip(), None, None, None
        except Exception:
            pass

        return None, None, None, None

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 15,
    ) -> List[SourceDTO]:
        clean_q = re.sub(r'["()]', " ", (query or "")).strip()
        if not clean_q:
            return []

        url = "https://archive.org/advancedsearch.php"
        aq = f'({clean_q}) AND mediatype:(texts)'
        if year_from:
            aq += f' AND year:[{int(year_from)} TO 2030]'

        params = {
            "q": aq,
            "fl[]": [
                "identifier",
                "title",
                "creator",
                "contributor",
                "date",
                "year",
                "publisher",
                "imprint",
                "description",
                "language",
            ],
            "rows": min(max(int(limit or 12), 1), 20),
            "page": 1,
            "output": "json",
        }
        headers = {"User-Agent": "SkripsiKu-AcademicResearch/1.0", "Accept": "application/json"}

        results: List[SourceDTO] = []
        async with httpx.AsyncClient(timeout=18.0, follow_redirects=True, headers=headers) as client:
            try:
                res = await client.get(url, params=params)
                if res.status_code != 200:
                    return []
                raw_docs = [
                    d for d in (((res.json().get("response") or {}).get("docs")) or [])
                    if isinstance(d, dict) and d.get("identifier") and d.get("title")
                ]

                enriched_docs = await asyncio.gather(
                    *[self._enrich_item_metadata(client, str(d["identifier"]).strip(), d) for d in raw_docs]
                )

                prepared = []
                for doc in enriched_docs:
                    ident = str(doc.get("identifier") or "").strip()
                    raw_title = doc.get("title")
                    if isinstance(raw_title, list):
                        raw_title = raw_title[0] if raw_title else ""
                    title_raw_str = re.sub(r"\s+", " ", str(raw_title or "")).strip()
                    if not ident or not title_raw_str:
                        continue

                    year = self._extract_original_year(doc)
                    if year_from and year and year < int(year_from):
                        continue

                    authors = self._parse_author_list(doc.get("creator"))
                    title, authors = self._clean_title_and_author(title_raw_str, authors)
                    author_names_lower = {
                        f"{a.given or ''} {a.family or ''}".strip().lower() for a in authors
                    }

                    desc_raw = doc.get("description")
                    if isinstance(desc_raw, list):
                        desc_raw = " ".join(str(x) for x in desc_raw)
                    abstract = re.sub(r"<[^>]+>", " ", str(desc_raw or ""))
                    abstract = re.sub(r"\s+", " ", abstract).strip()

                    real_publisher = self._extract_real_publisher(doc, abstract, author_names_lower)
                    prepared.append((doc, ident, title, authors, year, abstract, real_publisher))

                # Jalankan pemulihan penerbit eksternal secara paralel untuk item yang penerbitnya masih kosong
                async def resolve_one(entry):
                    doc, ident, title, authors, year, abstract, real_publisher = entry
                    ext_doi = None
                    ext_type = None
                    if not real_publisher:
                        found_pub, found_yr, found_doi, found_type = await self._lookup_publisher_external(
                            client, ident, doc.get("_djvu_txt_name"), title, authors
                        )
                        if found_pub:
                            real_publisher = found_pub
                        if not year and found_yr:
                            year = found_yr
                        ext_doi = found_doi
                        ext_type = found_type
                    return doc, ident, title, authors, year, abstract, real_publisher, ext_doi, ext_type

                resolved_entries = await asyncio.gather(*[resolve_one(e) for e in prepared])

                for doc, ident, title, authors, year, abstract, real_publisher, ext_doi, ext_type in resolved_entries:
                    venue_display = real_publisher or "Penerbit Tidak Tercantum (Arsip Digital)"
                    meta_blob = f"{title} {real_publisher or ''} {doc.get('issn') or ''} {doc.get('journal') or ''}".lower()
                    is_journal_item = (
                        ext_type == "journal-article"
                        or bool(doc.get("issn") or doc.get("journal"))
                        or bool(re.search(r"\b(jurnal|journal|vol\.|volume|no\.\s*\d+|issn)\b", meta_blob))
                    )
                    item_type = "journal-article" if is_journal_item else "book"

                    book_url = f"https://archive.org/details/{ident}"
                    lang_raw = doc.get("language")
                    if isinstance(lang_raw, list):
                        lang_raw = lang_raw[0] if lang_raw else ""
                    doc_lang = "id" if "ind" in str(lang_raw).lower() else (language or "en")

                    results.append(
                        SourceDTO(
                            doi=ext_doi,
                            title=title,
                            authors=authors,
                            year=year,
                            type=item_type,
                            venue=venue_display,
                            publisher=real_publisher,
                            url=book_url,
                            oa_url=book_url,
                            abstract=abstract[:480] if abstract else None,
                            language=doc_lang,
                            origin_db="archive_org",
                            external_id=ident,
                            flags={"open_access": True, "is_book": not is_journal_item},
                        )
                    )
            except Exception as e:
                print(f"Archive.org search error: {e}")

        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
