import asyncio
import re
import urllib.parse
from bs4 import BeautifulSoup
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO


def _fetch_chrome(url: str) -> str:
    try:
        from curl_cffi import requests as cffi_req
        r = cffi_req.get(url, impersonate="chrome", timeout=18, allow_redirects=True)
        if r.status_code == 200:
            return r.text or ""
    except Exception:
        pass
    return ""


class PutusanMkAdapter:
    name: str = "Direktori Putusan Mahkamah Konstitusi RI"
    enabled: bool = True

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 10,
    ) -> List[SourceDTO]:
        results: List[SourceDTO] = []
        q_enc = urllib.parse.quote_plus(query)
        url = f"https://www.mkri.id/perkara/persidangan/putusan?cari={q_enc}"

        try:
            html = await asyncio.to_thread(_fetch_chrome, url)
            if not html:
                return []
            soup = BeautifulSoup(html, "html.parser")
            seen_pdf = set()

            for a in soup.select("a[href*='putusan_mkri_']"):
                pdf_url = (a.get("href") or "").strip()
                if not pdf_url or pdf_url in seen_pdf:
                    continue
                seen_pdf.add(pdf_url)

                card = a.parent
                for _ in range(5):
                    if card and card.parent and len(" ".join(card.stripped_strings)) < 140:
                        card = card.parent

                raw_parts = list(card.stripped_strings) if card else []
                joined = " | ".join(raw_parts)

                m_no = re.search(r"No Perkara\s*\|\s*:\s*\|\s*([^|]+)", joined, re.I)
                m_pokok = re.search(r"Pokok Perkara\s*\|\s*:\s*\|\s*([^|]+)", joined, re.I)
                m_amar = re.search(r"Amar Putusan\s*\|\s*:\s*\|\s*([^|]+)", joined, re.I)

                no_perkara = m_no.group(1).strip() if m_no else ""
                pokok = m_pokok.group(1).strip() if m_pokok else ""
                amar = m_amar.group(1).strip() if m_amar else ""

                if no_perkara and pokok:
                    title_clean = f"Putusan MK RI Nomor {no_perkara} tentang {pokok}"
                elif no_perkara:
                    title_clean = f"Putusan MK RI Nomor {no_perkara}"
                else:
                    title_clean = f"Putusan Mahkamah Konstitusi RI ({query})"

                ym = re.search(r"/(20\d{2}|19\d{2})\b", no_perkara) or re.search(r"\b(20\d{2}|19\d{2})\b", joined)
                year = int(ym.group(1)) if ym else None
                if year_from and year and year < int(year_from):
                    continue

                abstract_txt = f"No. Perkara: {no_perkara}. Pokok Perkara: {pokok}. Amar Putusan: {amar}" if (no_perkara or pokok) else joined[:450]

                results.append(
                    SourceDTO(
                        title=title_clean[:260],
                        authors=[AuthorDTO(family="Mahkamah Konstitusi Republik Indonesia")],
                        year=year,
                        type="court-decision",
                        venue="Putusan Mahkamah Konstitusi RI",
                        publisher="Mahkamah Konstitusi RI",
                        city="Jakarta",
                        url=pdf_url,
                        oa_url=pdf_url,
                        abstract=abstract_txt[:500],
                        language="id",
                        origin_db="putusan_mk",
                        external_id=no_perkara or pdf_url,
                        flags={"open_access": True, "is_regulation": True, "court": "MK"},
                    )
                )
                if len(results) >= limit:
                    break
        except Exception as e:
            print(f"Putusan MK error: {e}")
        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
