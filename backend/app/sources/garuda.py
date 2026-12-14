import httpx
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


class GarudaAdapter:
    name: str = "Jurnal Akademik Indonesia (OpenAlex ID & SINTA)"
    enabled: bool = True

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 15,
    ) -> List[SourceDTO]:
        results: List[SourceDTO] = []
        url = "https://api.openalex.org/works"
        filters = ["institutions.country_code:id"]
        if year_from:
            filters.append(f"from_publication_date:{int(year_from)}-01-01")
        params = {
            "search": query,
            "filter": ",".join(filters),
            "per_page": min(int(limit or 15), 25),
            "mailto": "skripsiku.research@gmail.com",
        }
        headers = {"User-Agent": "SkripsiKu/1.0 (mailto:skripsiku.research@gmail.com)"}

        async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
            try:
                res = await client.get(url, params=params)
                if res.status_code != 200:
                    return []
                data = res.json()
                for work in data.get("results", []):
                    if not isinstance(work, dict):
                        continue
                    title = (work.get("title") or "").strip()
                    if not title:
                        continue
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
                    venue = ((loc.get("source") or {}).get("display_name")) or "Jurnal Akademik Indonesia"
                    oa_pdf = loc.get("pdf_url") or (work.get("open_access") or {}).get("oa_url")

                    results.append(
                        SourceDTO(
                            doi=doi.replace("https://doi.org/", "") if doi else None,
                            title=title,
                            authors=authors,
                            year=work.get("publication_year"),
                            type="journal-article",
                            venue=venue,
                            url=oa_pdf or doi or loc.get("landing_page_url"),
                            oa_url=oa_pdf,
                            abstract=abstract,
                            cited_by_count=int(work.get("cited_by_count") or 0),
                            language="id",
                            origin_db="jurnal_indonesia",
                            external_id=work.get("id"),
                            flags={"open_access": bool(oa_pdf)},
                        )
                    )
            except Exception as e:
                print(f"Jurnal Indonesia (OpenAlex ID) error: {e}")
        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
