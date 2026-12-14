import httpx
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO

class OpenAlexAdapter:
    name: str = "OpenAlex"
    enabled: bool = True

    def __init__(self, api_key: Optional[str] = None, email: Optional[str] = None):
        self.api_key = api_key
        self.email = email

    async def search(self, query: str, *, year_from: int|None, language: str|None, limit: int = 20) -> List[SourceDTO]:
        results = []
        url = "https://api.openalex.org/works"
        params = {"search": query, "per_page": limit}
        if self.email:
            params["mailto"] = self.email
        if self.api_key:
            params["api_key"] = self.api_key

        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                res = await client.get(url, params=params)
                if res.status_code != 200:
                    return []
                data = res.json()
                for work in data.get("results", []):
                    if not work or not isinstance(work, dict):
                        continue
                    title = work.get("title") or "Tanpa Judul"
                    doi = work.get("doi")
                    publication_year = work.get("publication_year")
                    cited_by = work.get("cited_by_count", 0)
                    
                    authors = []
                    for authorship in work.get("authorships", []):
                        if not authorship:
                            continue
                        author_info = authorship.get("author", {}) or {}
                        name = author_info.get("display_name", "")
                        if not name:
                            continue
                        parts = name.split(" ")
                        if len(parts) > 1:
                            authors.append(AuthorDTO(given=parts[0], family=" ".join(parts[1:])))
                        else:
                            authors.append(AuthorDTO(family=name))

                    abstract = ""
                    inv_index = work.get("abstract_inverted_index")
                    if inv_index and isinstance(inv_index, dict):
                        word_positions = []
                        for word, positions in inv_index.items():
                            if positions:
                                for pos in positions:
                                    word_positions.append((pos, word))
                        word_positions.sort(key=lambda x: x[0])
                        abstract = " ".join([w[1] for w in word_positions])

                    loc = work.get("primary_location") or {}
                    source_info = loc.get("source") or {} if loc else {}
                    venue = source_info.get("display_name") if source_info else None

                    results.append(SourceDTO(
                        doi=doi.replace("https://doi.org/", "") if doi else None,
                        title=title,
                        authors=authors,
                        year=publication_year,
                        type=work.get("type", "journal-article"),
                        venue=venue,
                        url=work.get("doi") or loc.get("landing_page_url"),
                        abstract=abstract,
                        cited_by_count=cited_by,
                        origin_db="openalex",
                        external_id=work.get("id")
                    ))
            except Exception as e:
                print(f"OpenAlex error: {e}")
        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
