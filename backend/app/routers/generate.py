import asyncio
import io
import re
from typing import Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from backend.app.db import get_db
from backend.app.models import Project, OutlineNode, SectionContent, Source, ProjectSource, UserProfile
from backend.app.writing.engine import WritingEngine
from backend.app.writing.thesis_memory import build_structured_thesis_memory
from backend.app.services.stats.appendix_map import compute_skripsi_appendix_map, get_appendix_number_for_item
from backend.app.llm.client import resolve_allowed_ai_engine, use_ai_engine
from backend.app.auth.subscription_guard import require_and_record_premium_writing_quota

from backend.app.auth.supabase_auth import get_current_user_optional, require_active_plan_for_project, require_project_access

router = APIRouter(
    prefix="/api/projects/{project_id}/generate",
    tags=["generate"],
    dependencies=[Depends(require_project_access), Depends(require_active_plan_for_project)],
)


class GenerateRequest(BaseModel):
    node_id: int
    ai_engine: Optional[str] = "standard"


class UpdateSectionRequest(BaseModel):
    content_md: str


from backend.app.services.generation.pagination_enrichment import (
    _download_pdf_bytes,
    _extract_clean_doi,
    _extract_meta_content,
    _extract_pages_from_ojs_html,
    _enrich_source_pagination,
)
from backend.app.services.generation.snapshots import (
    _SNAPSHOT_DIR,
    _MAX_SNAPSHOTS_PER_NODE,
    _snapshot_file_path,
    _load_node_snapshots,
    _save_node_snapshots,
    _record_node_snapshot,
)
from backend.app.services.generation.revision_service import (
    _build_doctype_revise_rules,
    _call_llm_for_revision,
)

@router.post("/")
async def generate_section_content(
    project_id: int,
    payload: GenerateRequest,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    resolved_engine = resolve_allowed_ai_engine(payload.ai_engine, current_user, db)
    require_and_record_premium_writing_quota(db, current_user, resolved_engine)
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    node = db.query(OutlineNode).filter(
        OutlineNode.id == payload.node_id,
        OutlineNode.project_id == project_id
    ).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bagian outline tidak ditemukan")

    source_rows = (
        db.query(Source, ProjectSource)
        .join(ProjectSource, Source.id == ProjectSource.source_id)
        .filter(
            ProjectSource.project_id == project_id,
            ProjectSource.state == "selected"
        )
        .all()
    )

    any_source_updated = False
    async with httpx.AsyncClient(verify=False) as http_client:
        for s, _ in source_rows:
            if await _enrich_source_pagination(s, http_client):
                any_source_updated = True
    if any_source_updated:
        db.commit()

    formatted_sources = []
    for s, ps in source_rows:
        formatted_sources.append({
            "id": s.id,
            "type": s.type or "journal-article",
            "title": s.title,
            "authors": s.authors or [],
            "year": s.year,
            "venue": s.venue,
            "volume": s.volume,
            "issue": s.issue,
            "pages": s.pages,
            "publisher": s.publisher,
            "city": s.city,
            "abstract": s.abstract,
            "doi": s.doi,
            "url": s.url,
            "oa_url": s.oa_url,
            "manual_page_hints": ps.manual_page_hints or {},
        })

    prev_rows = (
        db.query(OutlineNode, SectionContent)
        .join(SectionContent, OutlineNode.id == SectionContent.node_id)
        .filter(
            OutlineNode.project_id == project_id,
            OutlineNode.order < node.order
        )
        .order_by(OutlineNode.order)
        .all()
    )

    prev_summary = build_structured_thesis_memory(
        prev_rows=prev_rows,
        target_title=node.title or "",
        target_kind=node.kind or "",
        doc_type=project.doc_type or "skripsi",
    )

    # Auto-inject Data Statistik, Uji Hipotesis, Transkrip Wawancara, Grafik 300 DPI & Bagan Akademik
    ri_list = (project.project_settings or {}).get("research_inputs") or []
    _t_low = (node.title or "").lower()
    _k_low = (node.kind or "").lower()
    _is_bab2_ri = _k_low == "literature_review" or ("bab ii" in _t_low and "bab iii" not in _t_low) or "tinjauan pustaka" in _t_low or "landasan teori" in _t_low
    _is_bab3_ri = _k_low == "methodology" or "bab iii" in _t_low or "metode" in _t_low
    _is_bab4_ri = _k_low in ("discussion", "results", "analysis") or "bab iv" in _t_low or "hasil" in _t_low or "pembahasan" in _t_low

    matched_ri_items = []
    if ri_list:
        for ri in ri_list:
            rk = (ri.get("kind") or "").lower()
            dt = (ri.get("diagram_type") or "").lower()
            if _is_bab2_ri and rk == "diagram" and dt == "kerangka_berpikir":
                matched_ri_items.append(ri)
            elif _is_bab3_ri and ((rk == "diagram" and dt == "alur_penelitian") or rk == "data"):
                matched_ri_items.append(ri)
            elif _is_bab4_ri and rk in ("data", "audio", "image"):
                matched_ri_items.append(ri)

    appendix_map = compute_skripsi_appendix_map(ri_list) if (project.doc_type or "skripsi").lower().strip() == "skripsi" else []
    if matched_ri_items:
        ri_blocks = []
        lamp_ref_lines = []
        for idx_ri, ri in enumerate(matched_ri_items, 1):
            md_snip = (ri.get("markdown") or "").strip()
            lamp_no = get_appendix_number_for_item(appendix_map, ri.get("id"))
            lamp_tag = f" [Rujukan Resmi: Lampiran {lamp_no}]" if lamp_no else ""
            if lamp_no:
                lamp_ref_lines.append(f"- Lampiran {lamp_no}: {ri.get('label') or ri.get('filename') or ri.get('kind')}")
            if md_snip:
                ri_blocks.append(f"[DATA RIIL #{idx_ri} - {(ri.get('kind') or '').upper()}: {ri.get('label') or ''}{lamp_tag}]\n{md_snip[:9000]}")
        if ri_blocks:
            lamp_instruction = (
                "PETA NOMOR LAMPIRAN RESMI (WAJIB DIRUJUK DALAM NARASI, mis. '(lihat Lampiran 1)', '(selengkapnya pada Lampiran 2)'):\n"
                + "\n".join(dict.fromkeys(lamp_ref_lines))
                + "\n\n"
                if lamp_ref_lines
                else ""
            )
            lamp_ref_rule = (
                "Setiap kali membahas tabel statistik, grafik, transkrip, atau bagan tersebut, cantumkan rujukan nomor lampirannya secara eksplisit (misal: `(lihat Lampiran 1)`). "
                if lamp_ref_lines
                else "Rujuk tabel dan grafik secara langsung di dalam pembahasan (misal: 'sebagaimana disajikan pada Tabel 1' atau 'terlihat pada Grafik 1'); DILARANG menulis '(lihat Lampiran 1)' karena format jurnal/makalah tidak memakai halaman lampiran terpisah. "
            )
            ri_section = (
                "=== DATA PENELITIAN, HASIL UJI HIPOTESIS, GRAFIK, BAGAN, TRANSKRIP & DATA RIIL PENELITI ===\n"
                f"{lamp_instruction}"
                "WAJIB gunakan SELURUH angka statistik (OLS, Uji F, Uji t, Adjusted R-Square, Effect Size f^2, Sumbangan Efektif %, Uji Asumsi Klasik, ANOVA, Cronbach's Alpha, Rasio Keuangan & Tren YoY), "
                "tabel Markdown, kutipan transkrip wawancara, serta baris gambar `![...](/static/project_assets/...)` di bawah ini secara AKURAT pada bab ini. "
                f"{lamp_ref_rule}"
                "DILARANG mengubah angka hasil perhitungan atau mengarang data/lokasi fiktif.\n\n"
                + "\n\n".join(ri_blocks)
            )
            prev_summary = (prev_summary + "\n\n" + ri_section).strip()

    from backend.app.services.draft_continuation import build_custom_format_writing_prompt

    custom_rqs = []
    custom_style_profile = {}
    if isinstance(project.project_settings, dict):
        custom_rqs = [q.strip() for q in (project.project_settings.get("research_questions") or []) if q and q.strip()][:5]
        custom_style_profile = project.project_settings.get("custom_style_profile") or {}

    format_prompt_block = build_custom_format_writing_prompt(custom_style_profile)
    effective_section_guidance = (node.guidance or "").strip()
    if format_prompt_block:
        effective_section_guidance = (
            f"{effective_section_guidance}\n\n{format_prompt_block}".strip()
        )

    project_context = {
        "doc_type": project.doc_type,
        "research_type": project.research_type,
        "title": project.title,
        "theme": project.theme,
        "custom_research_questions": custom_rqs,
        "custom_format_rules": format_prompt_block,
    }

    with use_ai_engine(resolved_engine):
        engine = WritingEngine()
        result = await engine.write_section(
            section_title=node.title,
            section_guidance=effective_section_guidance,
            sources=formatted_sources,
            project_context=project_context,
            outline_node_kind=node.kind or "chapter",
            previous_chapters_summary=prev_summary,
        )


        # === AUTO-JUDGE CEPAT (AUDIT-ONLY) -> TERUSKAN TEMUAN KE HUMANIZER ===
        judge_report = None
        judge_issues_for_humanizer = []
        raw_generated_md = (result.get("content_md") or "").strip()
        if raw_generated_md and not raw_generated_md.startswith("[KESALAHAN"):
            try:
                audit_res = await asyncio.wait_for(
                    engine.judge_section(
                        section_title=node.title,
                        section_guidance=node.guidance or "",
                        current_content_md=raw_generated_md,
                        project_context=project_context,
                        audit_only=True,
                    ),
                    timeout=75.0,
                )
                judge_issues_for_humanizer = audit_res.get("issues", []) or []
                judge_report = {
                    "score": audit_res.get("score", 0),
                    "verdict": audit_res.get("verdict", "LULUS"),
                    "issues": judge_issues_for_humanizer,
                    "judge_model": audit_res.get("judge_model", getattr(getattr(engine, "judge_client", None), "model", "gemini/gemini-3-flash-preview")),
                    "auto_applied": False,
                    "forwarded_to_humanizer": bool(judge_issues_for_humanizer),
                }
            except Exception as exc:
                judge_report = {
                    "score": 0,
                    "verdict": "SKIPPED",
                    "issues": [f"Auto-Judge cepat dilewati: {exc}"],
                    "judge_model": getattr(getattr(engine, "judge_client", None), "model", "gemini/gemini-3-flash-preview"),
                    "auto_applied": False,
                    "forwarded_to_humanizer": False,
                }

            # === AUTO-HUMANIZE SETELAH AUTO-JUDGE (TERAPKAN TEMUAN AUDIT + BYPASS ZEROGPT & PLAGIARISME) ===
            final_for_hum = (result.get("content_md") or "").strip()
            if final_for_hum and not final_for_hum.startswith("[KESALAHAN"):
                try:
                    hum_res = await engine.humanize_section(
                        section_title=node.title,
                        current_content_md=final_for_hum,
                        project_context=project_context,
                        judge_issues=judge_issues_for_humanizer,
                    )
                    if isinstance(hum_res, dict) and hum_res.get("content_md"):
                        result["content_md"] = hum_res["content_md"]
                        if isinstance(judge_report, dict):
                            judge_report["humanized"] = True
                            if judge_issues_for_humanizer:
                                judge_report["auto_applied"] = True
                            judge_report["ai_metrics"] = hum_res.get("ai_metrics", {})
                except Exception as hum_err:
                    print(f"[Auto-Humanize Warning] {hum_err}")

        # === JAMINAN DETERMINISTIK: PASTIKAN TABEL STATISTIK, GRAFIK 300 DPI & BAGAN TIDAK HILANG OLEH LLM ===
        if matched_ri_items and result.get("content_md"):
            cur_md = str(result["content_md"])
            missing_blocks = []
            for ri in matched_ri_items:
                rk = (ri.get("kind") or "").lower()
                ri_md = (ri.get("markdown") or "").strip()
                if not ri_md:
                    continue
                lamp_no = get_appendix_number_for_item(appendix_map, ri.get("id"))
                lamp_ref_txt = f" (lihat Lampiran {lamp_no})" if lamp_no else ""
                if rk == "diagram" and ri.get("url") and ri["url"] not in cur_md:
                    missing_blocks.append(f"{ri_md}\n*Keterangan: Bagan selengkapnya juga dimuat pada Lampiran {lamp_no}.*" if lamp_no else ri_md)
                elif rk == "image" and _is_bab4_ri and ri.get("url") and ri["url"] not in cur_md:
                    missing_blocks.append(f"{ri_md}\n*Keterangan: Dokumentasi selengkapnya dimuat pada Lampiran {lamp_no}.*" if lamp_no else ri_md)
                elif rk == "data" and _is_bab4_ri:
                    # Pastikan grafik 300 DPI & tabel hipotesis lengkap masuk ke Bab IV
                    missing_parts = []
                    hyp_tbl = ((ri.get("hypothesis") or {}).get("table_md") or "").strip()
                    if hyp_tbl and "| :---" in hyp_tbl:
                        first_data_row = next((ln for ln in hyp_tbl.splitlines() if ln.strip().startswith("|") and "---" not in ln and "Variabel" not in ln and "Uji " not in ln and "Sumber" not in ln and "Metode" not in ln and "Item" not in ln and "N |" not in ln), "")
                        if first_data_row and first_data_row[:28] not in cur_md:
                            missing_parts.append(f"#### Ringkasan Tabel Uji Statistik — {ri.get('label') or 'Dataset'}{lamp_ref_txt}\n\n{hyp_tbl}")
                    for ch in (ri.get("charts") or []):
                        if ch.get("url") and ch["url"] not in cur_md:
                            missing_parts.append(ch.get("markdown") or f"![{ch.get('title', 'Grafik')}]({ch['url']})")
                    if missing_parts:
                        missing_blocks.append("\n\n".join(missing_parts))

            if missing_blocks:
                inject_txt = "\n\n" + "\n\n".join(missing_blocks) + "\n\n"
                fn_split = re.split(r"(\n---\s*\n###\s*Catatan Kaki|\n###\s*Catatan Kaki)", cur_md, maxsplit=1)
                if _is_bab4_ri:
                    m_42 = re.search(r"(?m)^###\s+4\.2\b", fn_split[0])
                    if m_42:
                        body_new = fn_split[0][:m_42.start()].rstrip() + inject_txt + fn_split[0][m_42.start():]
                    else:
                        body_new = fn_split[0].rstrip() + inject_txt
                else:
                    body_new = fn_split[0].rstrip() + inject_txt
                result["content_md"] = body_new + ("".join(fn_split[1:]) if len(fn_split) > 1 else "")

    section = db.query(SectionContent).filter(SectionContent.node_id == node.id).first()
    if not section:
        section = SectionContent(
            node_id=node.id,
            content_md=result["content_md"],
            status=result["status"],
            model_used=engine.llm_client.model,
            warnings=(result.get("warnings", []) if isinstance(result, dict) else [])
        )
        db.add(section)
    else:
        section.content_md = result["content_md"] if isinstance(result, dict) else str(result)
        section.status = result.get("status", "edited") if isinstance(result, dict) else "edited"
        section.version = (section.version or 1) + 1
        section.model_used = engine.llm_client.model
        section.warnings = (result.get("warnings", []) if isinstance(result, dict) else [])

    db.commit()
    db.refresh(section)

    return {
        "node_id": node.id,
        "title": node.title,
        "content_md": section.content_md,
        "status": section.status,
        "warnings": section.warnings or [],
        "judge_report": judge_report
    }


@router.get("/sections/{node_id}")
def get_section_content(project_id: int, node_id: int, db: Session = Depends(get_db)):
    node = db.query(OutlineNode).filter(
        OutlineNode.id == node_id,
        OutlineNode.project_id == project_id
    ).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bagian outline tidak ditemukan")

    section = db.query(SectionContent).filter(SectionContent.node_id == node_id).first()
    if not section:
        return {"node_id": node_id, "title": node.title, "content_md": "", "status": "empty"}

    return {
        "node_id": node_id,
        "title": node.title,
        "content_md": section.content_md,
        "status": section.status
    }


@router.patch("/sections/{node_id}")
def update_section_content(
    project_id: int,
    node_id: int,
    payload: UpdateSectionRequest,
    db: Session = Depends(get_db)
):
    node = db.query(OutlineNode).filter(
        OutlineNode.id == node_id,
        OutlineNode.project_id == project_id
    ).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bagian outline tidak ditemukan")

    section = db.query(SectionContent).filter(SectionContent.node_id == node_id).first()
    if not section:
        section = SectionContent(
            node_id=node_id,
            content_md=payload.content_md,
            status="edited"
        )
        db.add(section)
    else:
        section.content_md = payload.content_md
        section.status = "edited"
        section.version = (section.version or 1) + 1

    db.commit()
    db.refresh(section)

    return {
        "node_id": node_id,
        "title": node.title,
        "content_md": section.content_md,
        "status": section.status
    }


class HumanizeRequest(BaseModel):
    node_id: int
    content_md: str
    ai_engine: Optional[str] = "standard"


@router.post("/humanize")
async def humanize_section_content(
    project_id: int,
    payload: HumanizeRequest,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    resolved_engine = resolve_allowed_ai_engine(payload.ai_engine, current_user, db)
    require_and_record_premium_writing_quota(db, current_user, resolved_engine)
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    node = db.query(OutlineNode).filter(
        OutlineNode.id == payload.node_id,
        OutlineNode.project_id == project_id
    ).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bagian outline tidak ditemukan")

    project_context = {
        "doc_type": project.doc_type,
        "research_type": project.research_type,
        "title": project.title,
        "theme": project.theme,
    }

    with use_ai_engine(resolved_engine):
        engine = WritingEngine()
        result = await engine.humanize_section(
            section_title=node.title,
            current_content_md=payload.content_md,
            project_context=project_context,
        )

    section = db.query(SectionContent).filter(SectionContent.node_id == node.id).first()
    if not section:
        section = SectionContent(
            node_id=node.id,
            content_md=result["content_md"],
            status=result["status"],
            model_used=engine.llm_client.model,
            warnings=(result.get("warnings", []) if isinstance(result, dict) else [])
        )
        db.add(section)
    else:
        section.content_md = result["content_md"] if isinstance(result, dict) else str(result)
        section.status = result.get("status", "edited") if isinstance(result, dict) else "edited"
        section.version = (section.version or 1) + 1
        section.model_used = engine.llm_client.model
        section.warnings = (result.get("warnings", []) if isinstance(result, dict) else [])

    db.commit()
    db.refresh(section)

    return {
        "node_id": node.id,
        "title": node.title,
        "content_md": section.content_md,
        "status": section.status,
        "warnings": section.warnings or []
    }


class JudgeRequest(BaseModel):
    node_id: int
    content_md: str
    auto_apply: bool = False
    ai_engine: Optional[str] = "standard"


@router.post("/judge")
async def judge_section_content(
    project_id: int,
    payload: JudgeRequest,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    resolved_engine = resolve_allowed_ai_engine(payload.ai_engine, current_user, db)
    require_and_record_premium_writing_quota(db, current_user, resolved_engine)
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    node = db.query(OutlineNode).filter(
        OutlineNode.id == payload.node_id,
        OutlineNode.project_id == project_id
    ).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bagian outline tidak ditemukan")

    custom_rqs = []
    if isinstance(project.project_settings, dict):
        custom_rqs = [
            q.strip()
            for q in (project.project_settings.get("research_questions") or [])
            if q and q.strip()
        ][:5]

    project_context = {
        "doc_type": project.doc_type,
        "research_type": project.research_type,
        "title": project.title,
        "theme": project.theme,
        "custom_research_questions": custom_rqs,
    }

    with use_ai_engine(resolved_engine):
        engine = WritingEngine()
        audit_res = await engine.judge_section(
            section_title=node.title,
            section_guidance=node.guidance or "",
            current_content_md=payload.content_md,
            project_context=project_context,
        )

    if payload.auto_apply and audit_res.get("revised_content_md"):
        section = db.query(SectionContent).filter(SectionContent.node_id == node.id).first()
        if section:
            section.content_md = audit_res["revised_content_md"]
            section.status = "edited"
            section.version = (section.version or 1) + 1
            db.commit()
            db.refresh(section)

    return {
        "node_id": node.id,
        "title": node.title,
        "score": audit_res["score"],
        "verdict": audit_res["verdict"],
        "issues": audit_res["issues"],
        "revised_content_md": audit_res["revised_content_md"],
        "judge_model": audit_res["judge_model"],
    }


# ==============================================================================
# Riwayat Versi (Snapshot) per Bab - Maksimal 5 versi terakhir per node
# ==============================================================================

from typing import Optional as _SnapOpt

class SnapshotCreateRequest(BaseModel):
    content_md: str
    label: _SnapOpt[str] = "Snapshot Manual"



@router.get("/sections/{node_id}/snapshots")
def list_section_snapshots(project_id: int, node_id: int, db: Session = Depends(get_db)):
    node = db.query(OutlineNode).filter(OutlineNode.id == node_id, OutlineNode.project_id == project_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bab tidak ditemukan")
    return {"snapshots": _load_node_snapshots(project_id, node_id)}


@router.post("/sections/{node_id}/snapshots")
def create_section_snapshot(
    project_id: int,
    node_id: int,
    payload: SnapshotCreateRequest,
    db: Session = Depends(get_db),
):
    node = db.query(OutlineNode).filter(OutlineNode.id == node_id, OutlineNode.project_id == project_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bab tidak ditemukan")
    items = _record_node_snapshot(project_id, node_id, payload.content_md, payload.label or "Snapshot")
    return {"snapshots": items}


@router.post("/sections/{node_id}/snapshots/{snap_id}/restore")
def restore_section_snapshot(
    project_id: int,
    node_id: int,
    snap_id: str,
    db: Session = Depends(get_db),
):
    node = db.query(OutlineNode).filter(OutlineNode.id == node_id, OutlineNode.project_id == project_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bab tidak ditemukan")
    items = _load_node_snapshots(project_id, node_id)
    target = next((it for it in items if it.get("id") == snap_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Snapshot versi tidak ditemukan")

    section = db.query(SectionContent).filter(SectionContent.node_id == node_id).first()
    if section and (section.content_md or "").strip():
        _record_node_snapshot(project_id, node_id, section.content_md, "Cadangan Sebelum Pulihkan")

    restored_md = target.get("content_md") or ""
    if not section:
        section = SectionContent(node_id=node_id, content_md=restored_md, status="edited")
        db.add(section)
    else:
        section.content_md = restored_md
        section.status = "edited"
    db.commit()
    return {
        "content_md": restored_md,
        "snapshots": _load_node_snapshots(project_id, node_id),
    }


# ==============================================================================
# Revisi Terarah Berbasis Instruksi (Custom Prompt) - Adaptif Jurnal/Makalah/Skripsi
# ==============================================================================
class ReviseSectionRequest(BaseModel):
    node_id: int
    content_md: str
    instruction: str
    ai_engine: Optional[str] = "standard"



@router.post("/revise")
async def revise_section_with_instruction(
    project_id: int,
    payload: ReviseSectionRequest,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    resolved_engine = resolve_allowed_ai_engine(payload.ai_engine, current_user, db)
    require_and_record_premium_writing_quota(db, current_user, resolved_engine)
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    node = db.query(OutlineNode).filter(
        OutlineNode.id == payload.node_id,
        OutlineNode.project_id == project_id,
    ).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bagian outline tidak ditemukan")

    instruction = (payload.instruction or "").strip()
    if not instruction:
        raise HTTPException(status_code=400, detail="Instruksi revisi tidak boleh kosong.")

    current_md = (payload.content_md or "").strip()
    if not current_md:
        raise HTTPException(status_code=400, detail="Teks bab masih kosong. Silakan tulis bab terlebih dahulu.")

    # Cadangkan draf sebelum revisi ke snapshot riwayat versi
    _record_node_snapshot(project_id, node.id, current_md, "Sebelum Revisi Terarah")

    # Ambil ringkasan sumber terpilih proyek agar AI tidak berhalusinasi referensi
    selected_rows = (
        db.query(Source)
        .join(ProjectSource, ProjectSource.source_id == Source.id)
        .filter(ProjectSource.project_id == project_id, ProjectSource.state == "selected")
        .all()
    )
    src_lines = []
    for idx, s in enumerate(selected_rows[:20], start=1):
        auth_str = ""
        if isinstance(s.authors, list) and s.authors:
            first_a = s.authors[0]
            if isinstance(first_a, dict):
                auth_str = f"{first_a.get('given', '')} {first_a.get('family', '')}".strip()
            else:
                auth_str = str(first_a)
        src_lines.append(f"[{idx}] {auth_str} ({s.year or '-'}) - {s.title} ({s.venue or s.publisher or '-'})")
    sources_ctx = "\n".join(src_lines) if src_lines else "(Gunakan hanya referensi yang sudah ada di naskah.)"

    custom_rqs = []
    if isinstance(project.project_settings, dict):
        custom_rqs = [q.strip() for q in (project.project_settings.get("research_questions") or []) if q and q.strip()][:5]
    rq_ctx = "\n".join([f"{i+1}. {q}" for i, q in enumerate(custom_rqs)]) if custom_rqs else "(Mengikuti naskah)"

    rules_block = _build_doctype_revise_rules(project.doc_type, project.research_type, node.title)

    system_prompt = (
        "Anda adalah editor akademik hukum dan karya ilmiah Indonesia yang presisi.\n"
        "TUGAS UTAMA: Revisi draf naskah di bawah ini HANYA sesuai instruksi pengguna, "
        "dengan mempertahankan seluruh bagian lain yang tidak diminta untuk diubah.\n"
        f"{rules_block}\n"
        "- Keluarkan HANYA teks naskah hasil revisi lengkap dalam format Markdown bersih.\n"
        "- DILARANG menambahkan kata pengantar seperti 'Berikut hasil revisinya:' atau komentar penutup."
    )

    user_prompt = (
        f"JENIS DOKUMEN: {(project.doc_type or 'skripsi').upper()}\n"
        f"JUDUL PROYEK: {project.title}\n"
        f"BAGIAN YANG DIREVISI: {node.title}\n"
        f"PANDUAN BAGIAN: {node.guidance or '-'}\n"
        f"RUMUSAN MASALAH:\n{rq_ctx}\n\n"
        f"SUMBER TERPILIH PROYEK (hanya rujuk sumber ini jika menambah kutipan):\n{sources_ctx}\n\n"
        f"INSTRUKSI REVISI DARI PENGGUNA:\n{instruction}\n\n"
        f"DRAF NASKAH SAAT INI:\n{current_md}\n\n"
        "Berikan teks lengkap bagian ini setelah direvisi sesuai instruksi pengguna:"
    )

    with use_ai_engine(resolved_engine):
        engine = WritingEngine()
        revised_md = await _call_llm_for_revision(engine, system_prompt, user_prompt)

    # Bersihkan pembungkus code fence jika model tak sengaja menambahkannya
    revised_md = re.sub(r"^```(?:markdown|md)?\s*\n?", "", revised_md.strip(), flags=re.IGNORECASE)
    revised_md = re.sub(r"\n?```\s*$", "", revised_md).strip()

    section = db.query(SectionContent).filter(SectionContent.node_id == node.id).first()
    if not section:
        section = SectionContent(
            node_id=node.id,
            content_md=revised_md,
            status="edited",
            model_used=getattr(engine.llm_client, "model", None),
        )
        db.add(section)
    else:
        section.content_md = revised_md
        section.status = "edited"
        section.version = (section.version or 1) + 1
        section.model_used = getattr(engine.llm_client, "model", None)
    db.commit()
    db.refresh(section)

    return {
        "node_id": node.id,
        "title": node.title,
        "content_md": section.content_md,
        "status": section.status,
        "snapshots": _load_node_snapshots(project_id, node.id),
    }
