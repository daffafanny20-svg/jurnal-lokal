import httpx
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


class CoreApiAdapter:
    name: str = "CORE API (Open Access Repositories & Journals)"
    enabled: bool = True

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (api_key or "").strip()

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 15,
    ) -> List[SourceDTO]:
        if not self.api_key:
            return []

        results: List[SourceDTO] = []
        url = "https://api.core.ac.uk/v3/search/works"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "User-Agent": "SkripsiKu-AcademicResearch/1.0",
        }
        clean_term = query.replace('"', "").strip()
        params = {"q": clean_term, "limit": 8}

        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            try:
                res = await client.get(url, params=params, headers=headers)
                if res.status_code != 200:
                    print(f"CORE API HTTP {res.status_code}: {res.text[:120]}")
                    return []
                data = res.json()
                for item in data.get("results", []):
                    if not isinstance(item, dict):
                        continue
                    title = (item.get("title") or "").strip()
                    if not title:
                        continue
                    year = item.get("yearPublished")
                    if year_from and year and int(year) < int(year_from):
                        continue
                    doi = item.get("doi")

                    authors: List[AuthorDTO] = []
                    for author in item.get("authors", []):
                        name = author if isinstance(author, str) else (author.get("name") or "")
                        name = name.strip()
                        if not name:
                            continue
                        parts = name.split(" ")
                        if len(parts) > 1:
                            authors.append(AuthorDTO(given=parts[0], family=" ".join(parts[1:])))
                        else:
                            authors.append(AuthorDTO(family=name))

                    dl_url = item.get("downloadUrl")
                    src_urls = item.get("sourceFulltextUrls") or []
                    best_url = dl_url or (src_urls[0] if src_urls else None) or (f"https://doi.org/{doi}" if doi else None)
                    journals = item.get("journals") or []
                    venue = journals[0].get("title") if (journals and isinstance(journals[0], dict)) else item.get("publisher")

                    results.append(
                        SourceDTO(
                            doi=doi,
                            title=title,
                            authors=authors,
                            year=int(year) if year else None,
                            type="journal-article",
                            venue=venue,
                            publisher=item.get("publisher"),
                            url=best_url,
                            oa_url=dl_url,
                            abstract=item.get("abstract"),
                            origin_db="core_api",
                            external_id=str(item.get("id") or ""),
                            flags={"open_access": bool(dl_url)},
                        )
                    )
            except Exception as e:
                print(f"CORE API error: {type(e).__name__}: {e}")
        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
