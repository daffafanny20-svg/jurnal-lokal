import re
import httpx
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


class GoogleBooksAdapter:
    name: str = "Google Books (+ Open Book Catalogs)"
    enabled: bool = True

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    @staticmethod
    def _extract_year(published_date: Optional[str]) -> Optional[int]:
        if not published_date:
            return None
        m = re.search(r"\b(19\d{2}|20\d{2})\b", str(published_date))
        return int(m.group(1)) if m else None

    @staticmethod
    def _parse_authors(raw_names: List[str]) -> List[AuthorDTO]:
        authors: List[AuthorDTO] = []
        for raw in raw_names or []:
            clean = re.sub(r"\s+", " ", str(raw or "")).strip()
            if not clean:
                continue
            parts = clean.split(" ")
            if len(parts) > 1:
                authors.append(AuthorDTO(given=parts[0], family=" ".join(parts[1:])))
            else:
                authors.append(AuthorDTO(family=clean))
        return authors

    async def _fallback_book_catalogs(
        self,
        client: httpx.AsyncClient,
        query: str,
        year_from: Optional[int],
        language: Optional[str],
        limit: int,
    ) -> List[SourceDTO]:
        """Fallback katalog buku resmi (OpenAlex Books + Crossref Books) saat Google Books API terkena HTTP 429."""
        results: List[SourceDTO] = []
        seen_titles = set()

        # 1. OpenAlex Books (Polite Pool)
        try:
            filters = ["type:book"]
            if year_from:
                filters.append(f"from_publication_date:{int(year_from)}-01-01")
            r_oa = await client.get(
                "https://api.openalex.org/works",
                params={
                    "search": query,
                    "filter": ",".join(filters),
                    "per_page": min(max(limit, 5), 20),
                    "mailto": "skripsiku.research@gmail.com",
                },
                timeout=12.0,
            )
            if r_oa.status_code == 200:
                for work in r_oa.json().get("results") or []:
                    title = (work.get("title") or "").strip()
                    if not title or title.lower() in seen_titles:
                        continue
                    seen_titles.add(title.lower())
                    authors: List[AuthorDTO] = []
                    for au in work.get("authorships") or []:
                        nm = ((au or {}).get("author") or {}).get("display_name", "").strip()
                        if nm:
                            parts = nm.split(" ")
                            authors.append(
                                AuthorDTO(given=parts[0], family=" ".join(parts[1:]))
                                if len(parts) > 1
                                else AuthorDTO(family=nm)
                            )
                    loc = work.get("primary_location") or {}
                    src_obj = loc.get("source") or {}
                    publisher = (src_obj.get("display_name") or src_obj.get("host_organization_name") or "").strip() or None
                    doi_raw = work.get("doi") or ""
                    clean_doi = doi_raw.replace("https://doi.org/", "") if doi_raw else None
                    oa_pdf = loc.get("pdf_url") or (work.get("open_access") or {}).get("oa_url")
                    results.append(
                        SourceDTO(
                            doi=clean_doi,
                            title=title,
                            authors=authors,
                            year=work.get("publication_year"),
                            type="book",
                            venue=publisher or "OpenAlex Books",
                            publisher=publisher,
                            url=oa_pdf or doi_raw or loc.get("landing_page_url"),
                            oa_url=oa_pdf,
                            language=(work.get("language") or language or "id").lower(),
                            origin_db="google_books",
                            external_id=str(work.get("id") or title),
                            flags={"open_access": bool(oa_pdf), "is_book": True},
                        )
                    )
        except Exception:
            pass

        # 2. Crossref Books & Monographs
        if len(results) < limit:
            try:
                cr_params = {
                    "query.bibliographic": query,
                    "filter": "type:book,type:monograph,type:edited-book",
                    "rows": min(max(limit, 5), 20),
                    "mailto": "skripsiku.research@gmail.com",
                }
                if year_from:
                    cr_params["filter"] += f",from-pub-date:{int(year_from)}"
                r_cr = await client.get("https://api.crossref.org/works", params=cr_params, timeout=12.0)
                if r_cr.status_code == 200:
                    for item in ((r_cr.json().get("message") or {}).get("items")) or []:
                        titles = item.get("title") or []
                        title = (titles[0] if titles else "").strip()
                        if not title or title.lower() in seen_titles:
                            continue
                        seen_titles.add(title.lower())
                        authors: List[AuthorDTO] = []
                        for au in item.get("author") or []:
                            giv = (au.get("given") or "").strip()
                            fam = (au.get("family") or "").strip()
                            if giv or fam:
                                authors.append(AuthorDTO(given=giv, family=fam))
                        publisher = (item.get("publisher") or "").strip() or None
                        issued = ((item.get("issued") or {}).get("date-parts") or [[None]])[0]
                        yr = int(issued[0]) if issued and issued[0] else None
                        isbns = item.get("ISBN") or []
                        isbn_val = str(isbns[0]).strip() if isbns else None
                        doi_val = item.get("DOI")
                        results.append(
                            SourceDTO(
                                doi=doi_val,
                                title=title,
                                authors=authors,
                                year=yr,
                                type="book",
                                venue=publisher or "Crossref Books",
                                publisher=publisher,
                                url=item.get("URL") or (f"https://doi.org/{doi_val}" if doi_val else None),
                                abstract=f"ISBN: {isbn_val}" if isbn_val else None,
                                language=language or "id",
                                origin_db="google_books",
                                external_id=str(doi_val or isbn_val or title),
                                flags={"open_access": False, "is_book": True, "isbn": isbn_val},
                            )
                        )
            except Exception:
                pass

        return results[:limit]

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 10,
    ) -> List[SourceDTO]:
        clean_q = (query or "").strip()
        if not clean_q:
            return []

        url = "https://www.googleapis.com/books/v1/volumes"
        params = {
            "q": clean_q,
            "maxResults": min(max(int(limit), 1), 40),
            "printType": "books",
        }
        if language in ("id", "en"):
            params["langRestrict"] = language
        if self.api_key:
            params["key"] = self.api_key

        headers = {
            "User-Agent": "SkripsiKu/1.0 (Academic Literature Search)",
            "Accept": "application/json",
        }

        results: List[SourceDTO] = []
        async with httpx.AsyncClient(timeout=14.0, headers=headers) as client:
            try:
                res = await client.get(url, params=params)
                if res.status_code == 200:
                    items = res.json().get("items", [])
                    for item in items:
                        vol = item.get("volumeInfo") or {}
                        title = (vol.get("title") or "").strip()
                        if not title:
                            continue
                        subtitle = (vol.get("subtitle") or "").strip()
                        full_title = f"{title}: {subtitle}" if subtitle else title

                        year = self._extract_year(vol.get("publishedDate"))
                        if year_from and year and year < int(year_from):
                            continue

                        authors = self._parse_authors(vol.get("authors") or [])
                        publisher = (vol.get("publisher") or "").strip() or None
                        page_count = vol.get("pageCount")
                        pages_str = f"{page_count} hlm." if page_count else None

                        isbn_val = None
                        for ident in vol.get("industryIdentifiers") or []:
                            itype = (ident.get("type") or "").upper()
                            if itype == "ISBN_13" and ident.get("identifier"):
                                isbn_val = ident["identifier"].strip()
                                break
                            if itype == "ISBN_10" and ident.get("identifier") and not isbn_val:
                                isbn_val = ident["identifier"].strip()

                        desc = re.sub(r"<[^>]+>", " ", vol.get("description") or "")
                        desc = re.sub(r"\s+", " ", desc).strip()
                        if isbn_val:
                            desc = f"{desc} [ISBN: {isbn_val}]".strip() if desc else f"ISBN: {isbn_val}"

                        preview_link = (vol.get("previewLink") or vol.get("infoLink") or "").strip() or None
                        access_info = item.get("accessInfo") or {}
                        web_reader = (access_info.get("webReaderLink") or "").strip() or None
                        is_oa = (access_info.get("viewability") or "").upper() in ("ALL_PAGES", "PARTIAL")

                        results.append(
                            SourceDTO(
                                title=full_title,
                                authors=authors,
                                year=year,
                                type="book",
                                venue=publisher or "Google Books",
                                publisher=publisher,
                                pages=pages_str,
                                url=preview_link,
                                oa_url=web_reader or preview_link,
                                abstract=desc or None,
                                language=(vol.get("language") or language or "id").lower(),
                                origin_db="google_books",
                                external_id=str(item.get("id") or isbn_val or full_title),
                                flags={"open_access": is_oa, "is_book": True, "isbn": isbn_val},
                            )
                        )
            except Exception as e:
                print(f"GoogleBooks API error: {e}")

            if not results:
                results = await self._fallback_book_catalogs(client, clean_q, year_from, language, limit)

        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
