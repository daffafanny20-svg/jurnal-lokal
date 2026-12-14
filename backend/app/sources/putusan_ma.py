import asyncio
import re
import urllib.parse
from bs4 import BeautifulSoup
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO
from backend.app.sources.putusan_mk import _fetch_chrome


class PutusanMaAdapter:
    name: str = "JDIH & Putusan Mahkamah Agung RI"
    enabled: bool = True

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 12,
    ) -> List[SourceDTO]:
        results: List[SourceDTO] = []
        q_enc = urllib.parse.quote_plus(query)
        urls = [
            f"https://jdih.mahkamahagung.go.id/index.php/dokumen?q={q_enc}",
            f"https://jdih.mahkamahagung.go.id/index.php/dokumen?jenis=putusan&q={q_enc}",
        ]

        seen = set()
        for url in urls:
            if len(results) >= limit:
                break
            try:
                html = await asyncio.to_thread(_fetch_chrome, url)
                if not html:
                    continue
                soup = BeautifulSoup(html, "html.parser")
                for a in soup.select("a[href*='/legal-product/'], a[href*='/detail']"):
                    href = (a.get("href") or "").strip()
                    txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                    if not href or len(txt) < 10 or href in seen:
                        continue
                    # Bersihkan prefix angka statistik tampilan seperti "261.4Kx dilihat "
                    txt_clean = re.sub(r"^[\d.,]+[kKmM]?\s*x?\s*dilihat\s*", "", txt, flags=re.I).strip()
                    if len(txt_clean) < 8:
                        continue
                    seen.add(href)

                    parent = a.find_parent(["div", "tr", "li", "article"])
                    ctx = re.sub(r"\s+", " ", parent.get_text(" ", strip=True)) if parent else txt_clean
                    ym = re.search(r"\b(20\d{2}|19\d{2})\b", txt_clean + " " + ctx)
                    year = int(ym.group(1)) if ym else None
                    if year_from and year and year < int(year_from):
                        continue

                    full_url = href if href.startswith("http") else f"https://jdih.mahkamahagung.go.id/{href.lstrip('/')}"
                    results.append(
                        SourceDTO(
                            title=txt_clean[:250],
                            authors=[AuthorDTO(family="Mahkamah Agung Republik Indonesia")],
                            year=year,
                            type="court-decision",
                            venue="JDIH Mahkamah Agung RI",
                            publisher="Mahkamah Agung RI",
                            city="Jakarta",
                            url=full_url,
                            oa_url=full_url,
                            abstract=ctx[:480],
                            language="id",
                            origin_db="putusan_ma",
                            external_id=href,
                            flags={"open_access": True, "is_regulation": True, "court": "MA"},
                        )
                    )
                    if len(results) >= limit:
                        break
            except Exception as e:
                print(f"JDIH/Putusan MA error: {e}")
        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
