import httpx
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO

class CrossrefAdapter:
    name: str = "Crossref"
    enabled: bool = True

    def __init__(self, email: Optional[str] = None):
        self.email = email

    async def search(self, query: str, *, year_from: int|None, language: str|None, limit: int = 20) -> List[SourceDTO]:
        results = []
        url = "https://api.crossref.org/works"
        params = {"query": query, "rows": limit}
        headers = {}
        if self.email:
            headers["User-Agent"] = f"SkripsiKu/1.0 (mailto:{self.email})"

        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                res = await client.get(url, params=params, headers=headers)
                if res.status_code != 200:
                    return []
                items = res.json().get("message", {}).get("items", [])
                for item in items:
                    title_list = item.get("title", [])
                    title = title_list[0] if title_list else "Tanpa Judul"
                    doi = item.get("DOI")
                    
                    year = None
                    issued = item.get("issued", {}).get("date-parts", [])
                    if issued and issued[0]:
                        year = issued[0][0]

                    authors = []
                    for author in item.get("author", []):
                        authors.append(AuthorDTO(given=author.get("given"), family=author.get("family")))

                    results.append(SourceDTO(
                        doi=doi,
                        title=title,
                        authors=authors,
                        year=year,
                        type=item.get("type", "journal-article"),
                        venue=item.get("container-title", [None])[0],
                        publisher=item.get("publisher"),
                        url=item.get("URL") or (f"https://doi.org/{doi}" if doi else None),
                        abstract=item.get("abstract"),
                        origin_db="crossref",
                        external_id=doi
                    ))
            except Exception as e:
                print(f"Crossref error: {e}")
        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        url = f"https://api.crossref.org/works/{doi}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                res = await client.get(url)
                if res.status_code == 200:
                    item = res.json().get("message", {})
                    title_list = item.get("title", [])
                    return SourceDTO(
                        doi=doi,
                        title=title_list[0] if title_list else "Tanpa Judul",
                        year=item.get("issued", {}).get("date-parts", [[None]])[0][0],
                        origin_db="crossref",
                        external_id=doi
                    )
            except:
                pass
        return None
