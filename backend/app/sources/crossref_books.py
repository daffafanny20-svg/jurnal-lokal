import re
import httpx
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


class CrossrefBooksAdapter:
    name: str = "Crossref Books"
    enabled: bool = True

    def __init__(self, email: Optional[str] = None):
        self.email = email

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

        url = "https://api.crossref.org/works"
        filters = ["type:book", "type:monograph", "type:edited-book"]
        if year_from:
            filters.append(f"from-pub-date:{int(year_from)}")

        params = {
            "query": clean_q,
            "filter": ",".join(filters),
            "rows": min(max(int(limit), 1), 40),
        }
        headers = {"Accept": "application/json"}
        if self.email:
            headers["User-Agent"] = f"SkripsiKu/1.0 (mailto:{self.email})"
        else:
            headers["User-Agent"] = "SkripsiKu/1.0 (Academic Literature Search)"

        results: List[SourceDTO] = []
        async with httpx.AsyncClient(timeout=18.0, headers=headers) as client:
            try:
                res = await client.get(url, params=params)
                if res.status_code != 200:
                    return []
                items = res.json().get("message", {}).get("items", [])
                for item in items:
                    title_list = item.get("title") or []
                    title = title_list[0].strip() if title_list else ""
                    if not title:
                        continue

                    doi = (item.get("DOI") or "").strip() or None
                    year = None
                    issued = item.get("issued", {}).get("date-parts", [])
                    if issued and issued[0] and issued[0][0]:
                        year = int(issued[0][0])

                    authors: List[AuthorDTO] = []
                    raw_people = item.get("author") or item.get("editor") or []
                    for person in raw_people:
                        if person.get("family") or person.get("given"):
                            authors.append(AuthorDTO(given=person.get("given"), family=person.get("family")))
                        elif person.get("name"):
                            authors.append(AuthorDTO(family=person.get("name")))

                    publisher = (item.get("publisher") or "").strip() or None
                    pub_loc = (item.get("publisher-location") or "").strip() or None
                    full_publisher = publisher

                    isbns = item.get("ISBN") or []
                    isbn_val = str(isbns[0]).strip() if isbns else None

                    raw_abs = re.sub(r"<[^>]+>", " ", item.get("abstract") or "")
                    clean_abs = re.sub(r"\s+", " ", raw_abs).strip()
                    if isbn_val:
                        clean_abs = f"{clean_abs} [ISBN: {isbn_val}]".strip() if clean_abs else f"ISBN: {isbn_val}"

                    results.append(
                        SourceDTO(
                            doi=doi,
                            title=title,
                            authors=authors,
                            year=year,
                            type="book",
                            publisher=full_publisher,
                            city=pub_loc,
                            pages=item.get("page"),
                            url=item.get("URL") or (f"https://doi.org/{doi}" if doi else None),
                            abstract=clean_abs or None,
                            language=(item.get("language") or language or "en").lower(),
                            origin_db="crossref_books",
                            external_id=doi or isbn_val or title,
                            flags={"is_book": True, "isbn": isbn_val, "publish_place": pub_loc},
                        )
                    )
            except Exception as e:
                print(f"CrossrefBooks search error: {e}")

        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
