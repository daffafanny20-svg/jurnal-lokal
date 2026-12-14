import asyncio
import json
import re
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import Optional
from backend.app.db import get_db
from backend.app.models import Project
from backend.app.sources.manager import SourceManager
from backend.app.sources.ranking.engine import SourceRankingEngine
from backend.app.llm.client import LLMClient
from backend.app.config import settings

from backend.app.auth.supabase_auth import require_project_access

router = APIRouter(prefix="/api/projects/{project_id}/search", tags=["search"], dependencies=[Depends(require_project_access)])


async def _expand_query_with_9router(base_query: str, title: str, custom_rqs: list[str]) -> str:
    """Menggunakan 9Router untuk mengekstrak kata kunci akademis inti dari query & rumusan masalah."""
    search_llm = LLMClient(purpose="search")
    rq_part = f" | Rumusan Masalah: {'; '.join(custom_rqs)}" if custom_rqs else ""
    prompt = (
        f"Kata kunci awal: {base_query}\n"
        f"Judul penelitian: {title}{rq_part}\n\n"
        "Berikan 3-5 kata kunci akademis singkat (Bahasa Indonesia & istilah baku) yang paling relevan untuk mencari jurnal ilmiah. "
        "Tulis HANYA kata kunci dipisahkan spasi, tanpa penjelasan atau tanda baca."
    )
    try:
        resp = await asyncio.wait_for(
            search_llm.generate_completion(
                system_prompt="Anda adalah asisten pustakawan akademik. Jawab hanya dengan kata kunci pencarian singkat.",
                user_prompt=prompt,
            ),
            timeout=15.0,
        )
    except Exception:
        return base_query
    if not resp or resp.startswith("[KESALAHAN"):
        return base_query
    cleaned_kw = re.sub(r"[^a-zA-Z0-9\s-]", " ", resp)
    cleaned_kw = re.sub(r"\s+", " ", cleaned_kw).strip()
    return f"{base_query} {cleaned_kw[:120]}".strip() if cleaned_kw else base_query


def _classify_source_category(src: dict) -> str:
    """Mengklasifikasikan sumber menjadi 'peraturan', 'buku', atau 'jurnal'."""
    stype = (src.get("type") or "").lower().strip()
    origin = (src.get("origin_db") or "").lower().strip()
    if stype in ("statute", "legislation", "regulation") or origin in ("jdih_bpk", "peraturan_go_id"):
        return "peraturan"
    book_types = {"book", "monograph", "book-chapter", "reference-book", "edited-book"}
    if stype in book_types or origin in ("bintang_pusnas", "archive_org", "doab", "openlibrary", "google_books", "crossref_books", "repo_uinsatu"):
        return "buku"
    return "jurnal"


@router.get("/")
async def search_sources(
    project_id: int,
    q: str = Query(..., description="Kata kunci pencarian judul/tema"),
    year_from: Optional[int] = Query(2015),
    language: Optional[str] = Query(None),
    limit_per_adapter: int = Query(10),
    db: Session = Depends(get_db)
):
    project = db.query(Project).filter(Project.id == project_id).first()
    custom_rqs = []
    proj_title = ""
    proj_theme = ""
    if project:
        proj_title = project.title or ""
        proj_theme = project.theme or ""
        if isinstance(project.project_settings, dict):
            custom_rqs = [x.strip() for x in (project.project_settings.get("research_questions") or []) if x and x.strip()]

    # 1. Gunakan 9Router untuk memperkaya kata kunci pencarian berdasarkan judul & rumusan masalah
    enriched_query = await _expand_query_with_9router(q, proj_title, custom_rqs)

    manager = SourceManager(email=settings.contact_email, core_key=getattr(settings, "core_api_key", None))
    raw_results = await manager.search_all(
        query=q,
        year_from=year_from,
        language=language,
        limit_per_adapter=max(int(limit_per_adapter or 20), 20),
        project_title=proj_title,
        project_theme=proj_theme,
        research_questions=custom_rqs,
        min_books=25,
    )

    sources_dict = [s.model_dump() for s in raw_results]

    # 2. Ranking relevansi fokus pada kata kunci pilihan user, tema proyek, judul, dan rumusan masalah
    ranking_query = f"{q} {proj_theme} {proj_title} {' '.join(custom_rqs)}".strip()

    ranker = SourceRankingEngine()
    deduped = ranker.deduplicate(sources_dict)
    scored = ranker.calculate_scores(
        deduped,
        query_text=ranking_query,
        user_keywords=q,
        project_title=proj_title,
        project_theme=proj_theme,
        research_questions=custom_rqs,
    )

    for item in scored:
        item["source_category"] = _classify_source_category(item)
    return scored
