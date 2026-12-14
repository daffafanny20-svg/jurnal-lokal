import httpx
from urllib.parse import quote
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


class DoajAdapter:
    name: str = "DOAJ"
    enabled: bool = True

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 20,
    ) -> List[SourceDTO]:
        results: List[SourceDTO] = []
        clean_q = (query or "").strip()
        if not clean_q:
            return results

        # Bangun query pencarian artikel DOAJ (publik tanpa API key)
        if year_from:
            search_expr = f"({clean_q}) AND bibjson.year:[{int(year_from)} TO 2030]"
        else:
            search_expr = clean_q

        encoded_query = quote(search_expr, safe="")
        url = f"https://doaj.org/api/search/articles/{encoded_query}"
        params = {
            "page": 1,
            "pageSize": min(max(int(limit), 1), 50),
        }
        headers = {
            "Accept": "application/json",
            "User-Agent": "SkripsiKu/1.0 (Academic Literature Search)",
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                res = await client.get(url, params=params, headers=headers)
                if res.status_code != 200:
                    return []
                data = res.json()
                for item in data.get("results", []):
                    bib = item.get("bibjson") or {}
                    title = (bib.get("title") or "").strip() or "Tanpa Judul"

                    # Ekstrak DOI & identifier lain
                    doi = None
                    for ident in bib.get("identifier") or []:
                        if (ident.get("type") or "").lower() == "doi" and ident.get("id"):
                            doi = ident.get("id").strip()
                            break

                    # Tahun terbit
                    year = None
                    raw_year = str(bib.get("year") or "").strip()
                    if raw_year.isdigit():
                        year = int(raw_year)

                    # Penulis
                    authors: List[AuthorDTO] = []
                    for a in bib.get("author") or []:
                        full_name = (a.get("name") or "").strip()
                        if not full_name:
                            continue
                        parts = full_name.split(" ")
                        if len(parts) > 1:
                            authors.append(AuthorDTO(given=parts[0], family=" ".join(parts[1:])))
                        else:
                            authors.append(AuthorDTO(family=full_name))

                    # Jurnal, volume, issue, halaman, penerbit
                    journal_info = bib.get("journal") or {}
                    venue = (journal_info.get("title") or "").strip() or None
                    volume = str(journal_info.get("volume") or "").strip() or None
                    issue = str(journal_info.get("number") or "").strip() or None
                    publisher = (journal_info.get("publisher") or "").strip() or None

                    start_pg = str(bib.get("start_page") or "").strip()
                    end_pg = str(bib.get("end_page") or "").strip()
                    pages = f"{start_pg}-{end_pg}" if (start_pg and end_pg) else (start_pg or end_pg or None)

                    # Tautan full-text Open Access
                    oa_url = None
                    for lnk in bib.get("link") or []:
                        if lnk.get("url"):
                            oa_url = lnk.get("url").strip()
                            if (lnk.get("type") or "").lower() == "fulltext":
                                break

                    main_url = oa_url or (f"https://doi.org/{doi}" if doi else f"https://doaj.org/article/{item.get('id')}")
                    langs = journal_info.get("language") or []
                    doc_lang = langs[0].lower() if langs else (language or "id")

                    results.append(
                        SourceDTO(
                            doi=doi,
                            title=title,
                            authors=authors,
                            year=year,
                            type="journal-article",
                            venue=venue,
                            volume=volume,
                            issue=issue,
                            pages=pages,
                            publisher=publisher,
                            url=main_url,
                            oa_url=oa_url,
                            abstract=(bib.get("abstract") or "").strip() or None,
                            language=doc_lang,
                            origin_db="doaj",
                            external_id=str(item.get("id") or doi or ""),
                            flags={"open_access": True},
                        )
                    )
            except Exception as e:
                print(f"DOAJ search error: {e}")

        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        clean_doi = (doi or "").strip()
        if not clean_doi:
            return None
        matches = await self.search(f'doi:"{clean_doi}"', limit=1)
        return matches[0] if matches else None
