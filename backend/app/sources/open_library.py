import re
import httpx
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


class OpenLibraryAdapter:
    name: str = "Open Library"
    enabled: bool = True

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

        url = "https://openlibrary.org/search.json"
        params = {
            "q": clean_q,
            "limit": min(max(int(limit), 1), 40),
            "fields": "key,title,author_name,first_publish_year,publisher,publish_place,number_of_pages_median,isbn,language,ia,first_sentence",
        }
        headers = {
            "User-Agent": "SkripsiKu/1.0 (Academic Literature Search)",
            "Accept": "application/json",
        }

        results: List[SourceDTO] = []
        async with httpx.AsyncClient(timeout=18.0, headers=headers) as client:
            try:
                res = await client.get(url, params=params)
                if res.status_code != 200:
                    return []
                docs = res.json().get("docs", [])
                for doc in docs:
                    title = (doc.get("title") or "").strip()
                    if not title:
                        continue

                    year = doc.get("first_publish_year")
                    try:
                        year = int(year) if year is not None else None
                    except Exception:
                        year = None

                    if year_from and year and year < int(year_from):
                        continue

                    authors = self._parse_authors(doc.get("author_name") or [])
                    publishers = doc.get("publisher") or []
                    places = doc.get("publish_place") or []
                    publisher_str = str(publishers[0]).strip() if publishers else None
                    place_str = str(places[0]).strip() if places else None
                    full_publisher = publisher_str

                    pages_num = doc.get("number_of_pages_median")
                    pages_str = f"{pages_num} hlm." if pages_num else None

                    isbns = doc.get("isbn") or []
                    isbn_val = str(isbns[0]).strip() if isbns else None

                    ol_key = (doc.get("key") or "").strip()
                    book_url = f"https://openlibrary.org{ol_key}" if ol_key.startswith("/") else (ol_key or None)
                    ia_ids = doc.get("ia") or []
                    oa_url = f"https://archive.org/details/{ia_ids[0]}" if ia_ids else book_url

                    first_sent = doc.get("first_sentence")
                    if isinstance(first_sent, list) and first_sent:
                        snippet = str(first_sent[0]).strip()
                    elif isinstance(first_sent, str):
                        snippet = first_sent.strip()
                    else:
                        snippet = ""

                    meta_notes = []
                    if isbn_val:
                        meta_notes.append(f"ISBN: {isbn_val}")
                    if place_str:
                        meta_notes.append(f"Kota Terbit: {place_str}")
                    if publisher_str:
                        meta_notes.append(f"Penerbit: {publisher_str}")
                    abstract_text = " | ".join(meta_notes)
                    if snippet:
                        abstract_text = f"{snippet} ({abstract_text})" if abstract_text else snippet

                    langs = doc.get("language") or []
                    doc_lang = "id" if "ind" in langs else (language or "en")

                    results.append(
                        SourceDTO(
                            title=title,
                            authors=authors,
                            year=year,
                            type="book",
                            publisher=full_publisher,
                            city=place_str,
                            pages=pages_str,
                            url=book_url,
                            oa_url=oa_url,
                            abstract=abstract_text or None,
                            language=doc_lang,
                            origin_db="openlibrary",
                            external_id=ol_key or isbn_val or title,
                            flags={"open_access": bool(ia_ids), "is_book": True, "isbn": isbn_val, "publish_place": place_str},
                        )
                    )
            except Exception as e:
                print(f"OpenLibrary search error: {e}")

        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
