import asyncio
import os
import re
import urllib.parse
from bs4 import BeautifulSoup
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO
from backend.app.sources.legal_expander import expand_legal_concepts


class PeraturanGoIdAdapter:
    name: str = "Peraturan.go.id (Kementerian Hukum RI)"
    enabled: bool = False

    def _scrape_sync(self, search_terms: List[str], year_from: Optional[int], limit: int) -> List[SourceDTO]:
        from backend.app.config import settings
        from backend.app.sources.repo_uinsatu import _UINSATU_BROWSER_LOCK
        if not getattr(settings, "enable_browser_adapters", True):
            return []
        headless_mode = bool(getattr(settings, "browser_headless", False))
        with _UINSATU_BROWSER_LOCK:
            results: List[SourceDTO] = []
            seen = set()
            profile_dir = os.path.join("data", "pw_uinsatu_profile")
            os.makedirs(profile_dir, exist_ok=True)
            ctx = None
            browser_obj = None
            pw_driver = None
            try:
                import cloakbrowser
                key = os.getenv("CLOAKBROWSER_LICENSE_KEY", "").strip()
                if hasattr(cloakbrowser, "launch_persistent_context"):
                    ctx = cloakbrowser.launch_persistent_context(
                        user_data_dir=profile_dir,
                        headless=headless_mode,
                        humanize=True,
                        locale="id-ID",
                        license_key=key or None,
                        args=["--no-first-run", "--no-default-browser-check"],
                    )
            except Exception:
                ctx = None

            if ctx is None:
                try:
                    from playwright.sync_api import sync_playwright
                    pw_driver = sync_playwright().start()
                    ctx = pw_driver.chromium.launch_persistent_context(
                        user_data_dir=profile_dir,
                        headless=headless_mode,
                        locale="id-ID",
                        args=["--disable-blink-features=AutomationControlled"],
                    )
                except Exception:
                    if pw_driver:
                        pw_driver.stop()
                    return []

            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                for term in search_terms[:3]:
                    q_enc = urllib.parse.quote_plus(term)
                    url = f"https://peraturan.go.id/id/peraturan?tentang={q_enc}"
                    page.goto(url, wait_until="domcontentloaded", timeout=25000)
                    for _ in range(10):
                        html_now = page.content()
                        if re.search(r"/id/(uu|pp|perpres|perpu|permen)-", html_now, re.I):
                            break
                        page.wait_for_timeout(800)

                    soup = BeautifulSoup(page.content(), "html.parser")
                    for a in soup.find_all("a", href=True):
                        href = (a.get("href") or "").strip()
                        if not re.search(r"/id/(uu|pp|perpres|perpu|perppu|permen|peraturan)-", href, re.I):
                            continue
                        txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                        if len(txt) < 8 or href in seen:
                            continue
                        seen.add(href)
                        parent = a.find_parent(["div", "tr", "li", "article"])
                        ctx_txt = re.sub(r"\s+", " ", parent.get_text(" ", strip=True)) if parent else txt
                        ym = re.search(r"\b(20\d{2}|19\d{2})\b", ctx_txt)
                        year = int(ym.group(1)) if ym else None
                        if year_from and year and year < int(year_from):
                            continue
                        full_url = f"https://peraturan.go.id{href}" if href.startswith("/") else href
                        results.append(
                            SourceDTO(
                                title=txt,
                                authors=[AuthorDTO(family="Republik Indonesia")],
                                year=year,
                                type="statute",
                                venue="Lembaran Negara / Berita Negara Republik Indonesia",
                                publisher="Kementerian Hukum RI (peraturan.go.id)",
                                city="Jakarta",
                                url=full_url,
                                oa_url=full_url,
                                abstract=ctx_txt[:450],
                                language="id",
                                origin_db="peraturan_goid",
                                external_id=href,
                                flags={"open_access": True, "is_regulation": True},
                            )
                        )
                        if len(results) >= limit:
                            return results
            except Exception as e:
                print(f"[PeraturanGoId Scrape Warning] {e}", flush=True)
            finally:
                try:
                    if ctx:
                        ctx.close()
                except Exception:
                    pass
                try:
                    if browser_obj:
                        browser_obj.close()
                except Exception:
                    pass
                try:
                    if pw_driver:
                        pw_driver.stop()
                except Exception:
                    pass
            return results

    async def search(
        self,
        query: str,
        *,
        year_from: Optional[int] = None,
        language: Optional[str] = None,
        limit: int = 12,
    ) -> List[SourceDTO]:
        terms = expand_legal_concepts(query) or [query]
        return await asyncio.to_thread(self._scrape_sync, terms, year_from, limit)

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
