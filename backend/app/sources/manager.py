import asyncio
import re
from typing import Any, List, Optional
from backend.app.sources.base import SourceDTO
from backend.app.sources.open_alex import OpenAlexAdapter
from backend.app.sources.crossref import CrossrefAdapter
from backend.app.sources.doaj import DoajAdapter
from backend.app.sources.doab import DoabAdapter
from backend.app.sources.open_library import OpenLibraryAdapter
from backend.app.sources.google_books import GoogleBooksAdapter
from backend.app.sources.crossref_books import CrossrefBooksAdapter
from backend.app.sources.bintang_pusnas import BintangPusnasAdapter
from backend.app.sources.archive_org import ArchiveOrgAdapter
from backend.app.sources.core_api import CoreApiAdapter
from backend.app.sources.semantic_scholar import SemanticScholarAdapter
from backend.app.sources.oapen import OapenAdapter
from backend.app.sources.garuda import GarudaAdapter
from backend.app.sources.repo_uinsatu import RepoUinsatuAdapter
from backend.app.sources.zenodo import ZenodoAdapter
from backend.app.sources.putusan_ma import PutusanMaAdapter
from backend.app.sources.putusan_mk import PutusanMkAdapter
from backend.app.sources.jdih_bpk import JdihBpkAdapter
from rapidfuzz import fuzz

BOOK_ORIGINS = {"openlibrary", "google_books", "crossref_books", "doab", "oapen", "bintang_pusnas", "archive_org", "repo_uinsatu"}
BOOK_TYPES = {"book", "monograph", "book-chapter", "reference-book", "edited-book"}

STOPWORDS_ID_EN = {
    "dan", "atau", "yang", "di", "ke", "dari", "untuk", "pada", "dalam", "dengan",
    "tentang", "terhadap", "analisis", "studi", "tinjauan", "pengaruh", "implementasi",
    "perspektif", "menurut", "berdasarkan", "kasus", "kabupaten", "kota", "tahun",
    "upaya", "peran", "strategi", "efektivitas", "pelaksanaan", "penerapan",
    "the", "and", "of", "in", "to", "a", "an", "for", "on", "with", "study", "analysis",
}


class SourceManager:
    def __init__(self, email: Optional[str] = None, openalex_key: Optional[str] = None, core_key: Optional[str] = None):
        self.book_adapters = [
            GoogleBooksAdapter(),
            OpenLibraryAdapter(),
            CrossrefBooksAdapter(email=email),
            DoabAdapter(),
            BintangPusnasAdapter(),
            ArchiveOrgAdapter(),
            OapenAdapter(),
        ]
        self.journal_adapters = [
            OpenAlexAdapter(api_key=openalex_key, email=email),
            CrossrefAdapter(email=email),
            DoajAdapter(),
            CoreApiAdapter(api_key=core_key),
            SemanticScholarAdapter(),
            RepoUinsatuAdapter(),
            GarudaAdapter(),
            ZenodoAdapter(),
        ]
        self.regulation_adapters = [
            JdihBpkAdapter(),
            PutusanMaAdapter(),
            PutusanMkAdapter(),
        ]
        self.adapters = self.book_adapters + self.journal_adapters + self.regulation_adapters

    @staticmethod
    def _is_book(src: SourceDTO) -> bool:
        stype = (src.type or "").lower().strip()
        origin = (src.origin_db or "").lower().strip()
        return stype in BOOK_TYPES or origin in BOOK_ORIGINS

    @staticmethod
    def _extract_clean_tokens(text: str) -> List[str]:
        words = [
            w for w in re.findall(r"[a-zA-Z0-9\u00C0-\u024F]{3,}", (text or "").lower())
            if w not in STOPWORDS_ID_EN
        ]
        seen: List[str] = []
        for w in words:
            if w not in seen:
                seen.append(w)
        return seen

    @classmethod
    def _build_focused_queries(cls, query: str, title: str = "", theme: str = "") -> List[str]:
        """Menghasilkan daftar frasa pencarian spesifik (2-4 kata) yang terikat erat pada Kata Kunci, Tema, dan Judul."""
        candidates: List[str] = []

        def add_cand(q_str: str):
            clean = re.sub(r"\s+", " ", (q_str or "")).strip()
            if len(clean) >= 4 and clean.lower() not in [c.lower() for c in candidates]:
                candidates.append(clean)

        q_tokens = cls._extract_clean_tokens(query)
        th_tokens = cls._extract_clean_tokens(theme)
        ti_tokens = cls._extract_clean_tokens(title)

        # 1. Prioritas tertinggi: kueri persis yang diketik pengguna
        if query:
            add_cand(query)
        if len(q_tokens) >= 2:
            add_cand(" ".join(q_tokens[:3]))

        # 2. Kombinasi Kata Kunci User + Kata Kunci Inti Tema
        if th_tokens:
            add_cand(" ".join(th_tokens[:3]))
            if q_tokens:
                merged_q_th = []
                for w in (q_tokens[:2] + th_tokens[:2]):
                    if w not in merged_q_th:
                        merged_q_th.append(w)
                if len(merged_q_th) >= 2:
                    add_cand(" ".join(merged_q_th[:3]))

        # 3. Frasa inti dari Judul Penelitian (2-3 kata spesifik, bukan kata tunggal acak)
        if len(ti_tokens) >= 2:
            add_cand(" ".join(ti_tokens[:3]))
        if len(ti_tokens) >= 4:
            add_cand(" ".join(ti_tokens[2:5]))
        if q_tokens and ti_tokens:
            merged_q_ti = []
            for w in (q_tokens[:2] + ti_tokens[:2]):
                if w not in merged_q_ti:
                    merged_q_ti.append(w)
            if len(merged_q_ti) >= 2:
                add_cand(" ".join(merged_q_ti[:3]))

        return candidates if candidates else [query]

    async def search_all(
        self,
        query: str,
        year_from: int = None,
        language: str = None,
        limit_per_adapter: int = 20,
        project_title: str = "",
        project_theme: str = "",
        research_questions: Optional[List[str]] = None,
        min_books: int = 25,
        overall_timeout_s: float = 18.0,
    ) -> List[SourceDTO]:
        from backend.app.sources.legal_expander import expand_contextual_queries

        ctx_queries = await expand_contextual_queries(
            query=query,
            title=project_title,
            theme=project_theme,
            research_questions=research_questions,
        )
        book_queries = ctx_queries.get("books") or self._build_focused_queries(query, title=project_title, theme=project_theme)
        journal_queries = ctx_queries.get("journals") or self._build_focused_queries(query, title=project_title, theme=project_theme)
        reg_queries = ctx_queries.get("regulations") or [query]

        book_limit = max(int(limit_per_adapter or 20), 25)
        journal_limit = max(int(limit_per_adapter or 15), 15)

        global_sem = asyncio.Semaphore(14)
        adapter_sems = {id(a): asyncio.Semaphore(1) for a in self.adapters}

        async def _run_adapter(
            adapter: Any,
            q: str,
            *,
            year_from: Optional[int],
            language: Optional[str],
            limit: int,
            timeout_s: float = 12.0,
            retries: int = 0,
        ) -> List[SourceDTO]:
            is_browser = isinstance(adapter, RepoUinsatuAdapter)
            eff_timeout = min(15.0, float(overall_timeout_s)) if is_browser else min(timeout_s, float(overall_timeout_s))
            eff_retries = 0 if is_browser else retries
            a_sem = adapter_sems.setdefault(id(adapter), asyncio.Semaphore(1))

            for attempt in range(eff_retries + 1):
                try:
                    if is_browser:
                        async with a_sem:
                            res = await asyncio.wait_for(
                                adapter.search(q, year_from=year_from, language=language, limit=limit),
                                timeout=eff_timeout,
                            )
                    else:
                        async with global_sem:
                            async with a_sem:
                                res = await asyncio.wait_for(
                                    adapter.search(q, year_from=year_from, language=language, limit=limit),
                                    timeout=eff_timeout,
                                )
                    return res if isinstance(res, list) else []
                except asyncio.CancelledError:
                    return []
                except Exception as exc:
                    err_sig = f"{type(exc).__name__} {exc}".lower()
                    is_transient = isinstance(exc, asyncio.TimeoutError) or "timeout" in err_sig or "disconnected" in err_sig
                    if attempt < eff_retries and is_transient:
                        await asyncio.sleep(0.3)
                        continue
                    print(f"[{type(adapter).__name__}] {type(exc).__name__}: {exc}")
                    return []
            return []

        async def _gather_with_deadline(coros: list, deadline_s: float) -> List[SourceDTO]:
            if not coros:
                return []
            task_objs = [asyncio.create_task(c) for c in coros]
            done, pending = await asyncio.wait(task_objs, timeout=max(3.0, float(deadline_s)))
            for p in pending:
                p.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            collected: List[SourceDTO] = []
            for d in done:
                try:
                    res = d.result()
                    if isinstance(res, list):
                        collected.extend(res)
                except Exception as exc:
                    print(f"Adapter search exception: {type(exc).__name__}: {exc}")
            return collected

        tasks = []
        # Prioritaskan adapter peraturan di urutan terdepan agar tidak antre di belakang 28 task buku/jurnal
        reg_seed_query = " | ".join(reg_queries[:4]) if reg_queries else query
        for adapter in self.regulation_adapters:
            if adapter.enabled:
                if isinstance(adapter, JdihBpkAdapter):
                    tasks.append(_run_adapter(adapter, reg_seed_query, year_from=None, language=language, limit=25))
                else:
                    for rq in reg_queries[:2]:
                        tasks.append(_run_adapter(adapter, rq, year_from=None, language=language, limit=15))

        for adapter in self.book_adapters:
            if adapter.enabled:
                for q in book_queries[:2]:
                    tasks.append(_run_adapter(adapter, q, year_from=year_from, language=language, limit=book_limit))

        for adapter in self.journal_adapters:
            if adapter.enabled:
                if isinstance(adapter, (CoreApiAdapter, RepoUinsatuAdapter)):
                    q_slice = journal_queries[:1]
                else:
                    q_slice = journal_queries[:2]
                for q in q_slice:
                    tasks.append(_run_adapter(adapter, q, year_from=year_from, language=language, limit=journal_limit))

        all_sources: List[SourceDTO] = await _gather_with_deadline(tasks, overall_timeout_s)
        deduped = self.deduplicate(all_sources)
        book_count = sum(1 for s in deduped if self._is_book(s))

        if book_count < min_books and len(book_queries) > 2:
            extra_queries = book_queries[2:4]
            extra_tasks = []
            for adapter in self.book_adapters:
                if adapter.enabled:
                    for eq in extra_queries:
                        relaxed_year = min(int(year_from), 2010) if year_from else 2010
                        extra_tasks.append(_run_adapter(adapter, eq, year_from=relaxed_year, language=language, limit=25, timeout_s=7.0))
            if extra_tasks:
                extra_sources = await _gather_with_deadline(extra_tasks, 7.0)
                all_sources.extend(extra_sources)
                deduped = self.deduplicate(all_sources)

        return deduped

    @staticmethod
    def _is_regulation(src: SourceDTO) -> bool:
        stype = (src.type or "").lower().strip()
        origin = (src.origin_db or "").lower().strip()
        return stype in {"statute", "legislation", "regulation", "court-decision", "case"} or origin in {
            "jdih_bpk",
            "peraturan_go_id",
            "peraturan_goid",
            "putusan_ma",
            "putusan_mk",
        }

    def deduplicate(self, sources: List[SourceDTO]) -> List[SourceDTO]:
        unique_sources: List[SourceDTO] = []
        for source in sources:
            if not source.title:
                continue
            is_dup = False
            s_is_reg = self._is_regulation(source)
            s_url = (source.url or "").strip().lower()
            s_ext = (getattr(source, "external_id", None) or "").strip().lower()
            s_title = re.sub(r"\s+", " ", source.title.lower()).strip()

            for existing in unique_sources:
                if source.doi and existing.doi and source.doi.lower() == existing.doi.lower():
                    is_dup = True
                    break
                if s_is_reg and self._is_regulation(existing):
                    e_url = (existing.url or "").strip().lower()
                    e_ext = (getattr(existing, "external_id", None) or "").strip().lower()
                    e_title = re.sub(r"\s+", " ", existing.title.lower()).strip()
                    # Peraturan/UU perubahan punya judul sangat mirip (>85%), jadi jangan hapus hanya berdasar fuzzy title
                    if (s_url and e_url and s_url == e_url) or (s_ext and e_ext and s_ext == e_ext) or s_title == e_title:
                        is_dup = True
                        break
                    continue
                if fuzz.ratio(s_title, existing.title.lower()) > 85:
                    is_dup = True
                    break
            if not is_dup:
                unique_sources.append(source)
        return unique_sources
