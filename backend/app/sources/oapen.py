import re
import httpx
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


class OapenAdapter:
    name: str = "OAPEN Open Access Academic Books"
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
        url = "https://library.oapen.org/rest/search"
        params = {"query": query, "expand": "metadata,bitstreams"}
        headers = {"Accept": "application/json", "User-Agent": "SkripsiKu-AcademicResearch/1.0"}

        async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
            try:
                res = await client.get(url, params=params)
                if res.status_code != 200:
                    return []
                items = res.json()
                if not isinstance(items, list):
                    return []

                for item in items[:limit]:
                    meta = item.get("metadata") or []
                    title = ""
                    authors: List[AuthorDTO] = []
                    year: Optional[int] = None
                    abstract = ""
                    publisher = "OAPEN Library"
                    doi = None

                    for m in meta:
                        k = (m.get("key") or "").lower()
                        v = (m.get("value") or "").strip()
                        if not v:
                            continue
                        if k == "dc.title" and not title:
                            title = v
                        elif k in ("dc.contributor.author", "dc.creator"):
                            if "," in v:
                                fam, giv = [x.strip() for x in v.split(",", 1)]
                                authors.append(AuthorDTO(given=giv, family=fam))
                            else:
                                parts = v.split(" ")
                                authors.append(
                                    AuthorDTO(given=parts[0], family=" ".join(parts[1:]))
                                    if len(parts) > 1
                                    else AuthorDTO(family=v)
                                )
                        elif k == "dc.date.issued" and not year:
                            ym = re.search(r"(19\d{2}|20\d{2})", v)
                            if ym:
                                year = int(ym.group(1))
                        elif k == "dc.description.abstract" and not abstract:
                            abstract = v
                        elif k == "dc.publisher":
                            publisher = v
                        elif k in ("dc.identifier.doi", "oapen.identifier.doi"):
                            doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", v, flags=re.I)

                    if not title:
                        continue
                    if year_from and year and year < int(year_from):
                        continue

                    handle = item.get("handle") or ""
                    landing = f"https://library.oapen.org/handle/{handle}" if handle else None
                    pdf_url = None
                    for bs in item.get("bitstreams") or []:
                        if (bs.get("mimeType") or "").lower() == "application/pdf" and bs.get("retrieveLink"):
                            pdf_url = f"https://library.oapen.org{bs['retrieveLink']}"
                            break

                    results.append(
                        SourceDTO(
                            doi=doi,
                            title=title,
                            authors=authors,
                            year=year,
                            type="book",
                            publisher=publisher,
                            url=pdf_url or landing,
                            oa_url=pdf_url or landing,
                            abstract=abstract,
                            origin_db="oapen",
                            external_id=str(item.get("uuid") or handle),
                            flags={"open_access": True},
                        )
                    )
            except Exception as e:
                print(f"OAPEN error: {e}")
        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
