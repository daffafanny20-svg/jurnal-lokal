import re
import httpx
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


_ALLOWED_SUBTYPES = {"article", "conferencepaper", "book", "section"}
_GENERIC_VENUE_RE = re.compile(
    r"^(?:zenodo(?:\s+open\s+(?:science\s+)?repository)?|cern|preprint|working\s*paper|"
    r"draft|manuscript|self[\-\s]?published|none|n/?a|unknown|tanpa\s+penerbit|-+)$",
    re.IGNORECASE,
)


def _clean_official_name(val: Optional[str]) -> str:
    txt = re.sub(r"\s+", " ", str(val or "")).strip()
    if not txt or len(txt) < 3:
        return ""
    if _GENERIC_VENUE_RE.match(txt):
        return ""
    low = txt.lower()
    if "zenodo" in low or "osf.io" in low or "preprint" in low:
        return ""
    return txt


class ZenodoAdapter:
    name: str = "Zenodo Open Science Repository"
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
        target_limit = max(1, int(limit or 15))
        fetch_size = min(max(target_limit * 3, 30), 50)
        url = "https://zenodo.org/api/records"
        params = {
            "q": query,
            "type": "publication",
            "size": fetch_size,
            "sort": "bestmatch",
        }

        dto_fields = set(getattr(SourceDTO, "model_fields", {}) or getattr(SourceDTO, "__annotations__", {}))

        async with httpx.AsyncClient(timeout=14.0, follow_redirects=True) as client:
            try:
                res = await client.get(url, params=params)
                if res.status_code != 200:
                    return []
                hits = (res.json().get("hits") or {}).get("hits") or []
                for h in hits:
                    if len(results) >= target_limit:
                        break
                    meta = h.get("metadata") or {}
                    title = (meta.get("title") or "").strip()
                    if not title:
                        continue

                    # 1. Saring ketat hanya publikasi ilmiah resmi (tolak preprint, working paper, dll.)
                    res_type_obj = meta.get("resource_type") or {}
                    rtype = (res_type_obj.get("type") or "").lower().strip()
                    subtype = (res_type_obj.get("subtype") or "").lower().strip()
                    if rtype != "publication" or subtype not in _ALLOWED_SUBTYPES:
                        continue

                    # 2. Wajib memiliki jurnal, prosiding, atau penerbit resmi (bukan unggahan mandiri Zenodo)
                    journal_obj = meta.get("journal") or {}
                    imprint_obj = meta.get("imprint") or {}
                    part_of_obj = meta.get("part_of") or {}
                    meeting_obj = meta.get("meeting") or {}

                    journal_title = _clean_official_name(journal_obj.get("title"))
                    imprint_pub = _clean_official_name(imprint_obj.get("publisher"))
                    part_of_title = _clean_official_name(part_of_obj.get("title"))
                    meeting_title = _clean_official_name(meeting_obj.get("title"))

                    if subtype == "article":
                        if not journal_title:
                            continue
                        official_venue = journal_title
                        official_publisher = imprint_pub or journal_title
                    elif subtype == "conferencepaper":
                        official_venue = journal_title or part_of_title or meeting_title
                        official_publisher = imprint_pub or meeting_title or official_venue
                        if not official_venue:
                            continue
                    else:  # book / section
                        official_venue = part_of_title or imprint_pub
                        official_publisher = imprint_pub or part_of_title
                        if not official_publisher:
                            continue

                    pub_date = str(meta.get("publication_date") or "")
                    ym = re.search(r"(19\d{2}|20\d{2})", pub_date)
                    year = int(ym.group(1)) if ym else None
                    if year_from and year and year < int(year_from):
                        continue

                    authors: List[AuthorDTO] = []
                    for cr in meta.get("creators") or []:
                        nm = (cr.get("name") or "").strip()
                        if not nm:
                            continue
                        if "," in nm:
                            fam, giv = [x.strip() for x in nm.split(",", 1)]
                            authors.append(AuthorDTO(given=giv, family=fam))
                        else:
                            parts = nm.split(" ")
                            authors.append(
                                AuthorDTO(given=parts[0], family=" ".join(parts[1:]))
                                if len(parts) > 1
                                else AuthorDTO(family=nm)
                            )

                    doi = meta.get("doi") or h.get("doi")
                    files = h.get("files") or []
                    pdf_url = None
                    for f_obj in files:
                        link = (f_obj.get("links") or {}).get("self") or ""
                        if link.lower().endswith(".pdf"):
                            pdf_url = link
                            break
                    landing = (h.get("links") or {}).get("self_html") or (f"https://doi.org/{doi}" if doi else None)
                    desc_raw = re.sub(r"<[^>]+>", " ", meta.get("description") or "")
                    desc_clean = re.sub(r"\s+", " ", desc_raw).strip()

                    mapped_type = "book" if subtype in ("book", "section") else "journal-article"

                    payload = {
                        "doi": doi,
                        "title": title,
                        "authors": authors,
                        "year": year,
                        "type": mapped_type,
                        "venue": official_venue,
                        "publisher": official_publisher,
                        "url": pdf_url or landing,
                        "oa_url": pdf_url or landing,
                        "abstract": desc_clean[:500],
                        "origin_db": "zenodo",
                        "external_id": str(h.get("id") or ""),
                        "flags": {"open_access": True, "peer_reviewed": True},
                    }

                    # Lengkapi volume, issue, pages, city bila didukung SourceDTO
                    extra_meta = {
                        "volume": (journal_obj.get("volume") or "").strip() or None,
                        "issue": (journal_obj.get("issue") or "").strip() or None,
                        "pages": (journal_obj.get("pages") or part_of_obj.get("pages") or "").strip() or None,
                        "city": (imprint_obj.get("place") or "").strip() or None,
                    }
                    for k, v in extra_meta.items():
                        if k in dto_fields and v:
                            payload[k] = v

                    results.append(SourceDTO(**payload))
            except Exception as e:
                print(f"Zenodo error: {e}")
        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
