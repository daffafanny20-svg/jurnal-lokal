import httpx
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


class SemanticScholarAdapter:
    name: str = "Semantic Scholar Academic Graph"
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
        url = "https://api.semanticscholar.org/graph/v1/paper/search"
        params = {
            "query": query,
            "limit": min(limit, 30),
            "fields": "title,authors,year,venue,publicationTypes,externalIds,url,openAccessPdf,abstract,citationCount",
        }
        if year_from:
            params["year"] = f"{int(year_from)}-"

        headers = {"User-Agent": "SkripsiKu-AcademicResearch/1.0"}
        async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
            try:
                res = await client.get(url, params=params)
                if res.status_code != 200:
                    return []
                data = res.json()
                for item in data.get("data", []):
                    if not isinstance(item, dict):
                        continue
                    title = (item.get("title") or "").strip()
                    if not title:
                        continue

                    ext_ids = item.get("externalIds") or {}
                    doi = ext_ids.get("DOI")
                    oa_pdf = (item.get("openAccessPdf") or {}).get("url")
                    landing_url = oa_pdf or item.get("url") or (f"https://doi.org/{doi}" if doi else None)

                    authors: List[AuthorDTO] = []
                    for au in item.get("authors") or []:
                        name = (au.get("name") or "").strip()
                        if not name:
                            continue
                        parts = name.split(" ")
                        if len(parts) > 1:
                            authors.append(AuthorDTO(given=parts[0], family=" ".join(parts[1:])))
                        else:
                            authors.append(AuthorDTO(family=name))

                    pub_types = [t.lower() for t in (item.get("publicationTypes") or [])]
                    src_type = "book" if "book" in pub_types else "journal-article"

                    results.append(
                        SourceDTO(
                            doi=doi,
                            title=title,
                            authors=authors,
                            year=item.get("year"),
                            type=src_type,
                            venue=item.get("venue"),
                            url=landing_url,
                            oa_url=oa_pdf,
                            abstract=item.get("abstract"),
                            cited_by_count=int(item.get("citationCount") or 0),
                            origin_db="semantic_scholar",
                            external_id=item.get("paperId"),
                            flags={"open_access": bool(oa_pdf)},
                        )
                    )
            except Exception as e:
                print(f"Semantic Scholar error: {e}")
        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
