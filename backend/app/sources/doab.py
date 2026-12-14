import re
import xml.etree.ElementTree as ET
import httpx
from bs4 import BeautifulSoup
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


class DoabAdapter:
    name: str = "DOAB (Open Access Books)"
    enabled: bool = True

    @staticmethod
    def _extract_year(text: Optional[str]) -> Optional[int]:
        if not text:
            return None
        m = re.search(r"\b(19\d{2}|20\d{2})\b", str(text))
        return int(m.group(1)) if m else None

    @staticmethod
    def _parse_authors(raw_names: List[str]) -> List[AuthorDTO]:
        authors: List[AuthorDTO] = []
        for raw in raw_names:
            clean = re.sub(r"\s+", " ", (raw or "")).strip()
            if not clean:
                continue
            if "," in clean:
                parts = [p.strip() for p in clean.split(",", 1)]
                authors.append(AuthorDTO(family=parts[0], given=parts[1] if len(parts) > 1 else None))
            else:
                parts = clean.split(" ")
                if len(parts) > 1:
                    authors.append(AuthorDTO(given=parts[0], family=" ".join(parts[1:])))
                else:
                    authors.append(AuthorDTO(family=clean))
        return authors

    async def _search_opensearch(
        self, client: httpx.AsyncClient, query: str, year_from: Optional[int], language: Optional[str], limit: int
    ) -> List[SourceDTO]:
        results: List[SourceDTO] = []
        url = "https://directory.doabooks.org/open-search/discover"
        params = {"query": query, "rpp": min(max(int(limit), 1), 50), "format": "atom"}
        res = await client.get(url, params=params)
        if res.status_code != 200 or "<entry" not in res.text:
            return []

        root = ET.fromstring(res.text)
        ns = {"atom": "http://www.w3.org/2005/Atom", "dc": "http://purl.org/dc/elements/1.1/"}
        for entry in root.findall("atom:entry", ns):
            title_el = entry.find("atom:title", ns)
            title = (title_el.text or "").strip() if title_el is not None else "Tanpa Judul"

            link_el = entry.find("atom:link", ns)
            href = (link_el.attrib.get("href") or "").strip() if link_el is not None else None
            if href and href.startswith("/"):
                href = f"https://directory.doabooks.org{href}"

            summary_el = entry.find("atom:summary", ns)
            abstract = (summary_el.text or "").strip() if summary_el is not None else None

            pub_el = entry.find("atom:published", ns) or entry.find("atom:updated", ns)
            year = self._extract_year(pub_el.text if pub_el is not None else abstract)
            if year_from and year and year < int(year_from):
                continue

            raw_authors = [
                (a.find("atom:name", ns).text or "").strip()
                for a in entry.findall("atom:author", ns)
                if a.find("atom:name", ns) is not None and a.find("atom:name", ns).text
            ]
            authors = self._parse_authors(raw_authors)

            id_el = entry.find("atom:id", ns)
            ext_id = (id_el.text or href or "").strip() if id_el is not None else (href or "")

            results.append(
                SourceDTO(
                    title=title,
                    authors=authors,
                    year=year,
                    type="book",
                    publisher="DOAB Open Access Books",
                    url=href,
                    oa_url=href,
                    abstract=abstract,
                    language=language or "en",
                    origin_db="doab",
                    external_id=ext_id,
                    flags={"open_access": True, "is_book": True},
                )
            )
            if len(results) >= limit:
                break
        return results

    async def _search_discover_html(
        self, client: httpx.AsyncClient, query: str, year_from: Optional[int], language: Optional[str], limit: int
    ) -> List[SourceDTO]:
        results: List[SourceDTO] = []
        url = "https://directory.doabooks.org/discover"
        params = {"query": query, "rpp": min(max(int(limit), 1), 50)}
        res = await client.get(url, params=params)
        if res.status_code != 200:
            return []

        soup = BeautifulSoup(res.text, "html.parser")
        items = soup.select("div.ds-artifact-item, li.ds-artifact-item")
        for item in items:
            a_tag = item.select_one("div.artifact-title a, h4 a, a[href*='/handle/']")
            if not a_tag:
                continue
            title = a_tag.get_text(" ", strip=True) or "Tanpa Judul"
            href = (a_tag.get("href") or "").strip()
            if href.startswith("/"):
                href = f"https://directory.doabooks.org{href}"

            author_el = item.select_one(".author, .ds-dc_contributor_author-authority")
            raw_authors = [x.strip() for x in author_el.get_text(";").split(";") if x.strip()] if author_el else []
            authors = self._parse_authors(raw_authors)

            date_el = item.select_one(".date, .publisher-date")
            year = self._extract_year(date_el.get_text(" ", strip=True) if date_el else item.get_text(" ", strip=True))
            if year_from and year and year < int(year_from):
                continue

            pub_el = item.select_one(".publisher")
            publisher = pub_el.get_text(" ", strip=True) if pub_el else "DOAB Open Access Books"

            abs_el = item.select_one(".artifact-abstract")
            abstract = abs_el.get_text(" ", strip=True) if abs_el else None

            results.append(
                SourceDTO(
                    title=title,
                    authors=authors,
                    year=year,
                    type="book",
                    publisher=publisher,
                    url=href,
                    oa_url=href,
                    abstract=abstract,
                    language=language or "en",
                    origin_db="doab",
                    external_id=href,
                    flags={"open_access": True, "is_book": True},
                )
            )
            if len(results) >= limit:
                break
        return results

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 20,
    ) -> List[SourceDTO]:
        clean_q = (query or "").strip()
        if not clean_q:
            return []

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SkripsiKu/1.0",
            "Accept": "application/atom+xml,application/xml,text/html,*/*;q=0.8",
        }

        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=headers) as client:
            try:
                res = await self._search_opensearch(client, clean_q, year_from, language, limit)
                if res:
                    return res
            except Exception as e:
                print(f"DOAB OpenSearch fallback: {e}")

            try:
                return await self._search_discover_html(client, clean_q, year_from, language, limit)
            except Exception as e:
                print(f"DOAB Discover HTML error: {e}")
                return []

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        clean_doi = (doi or "").strip()
        if not clean_doi:
            return None
        matches = await self.search(clean_doi, limit=1)
        return matches[0] if matches else None
