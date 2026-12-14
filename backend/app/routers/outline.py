from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from backend.app.db import get_db
from backend.app.models import Project, OutlineNode, SectionContent

from backend.app.auth.supabase_auth import require_active_plan_for_project, require_project_access

router = APIRouter(
    prefix="/api/projects/{project_id}/outline",
    tags=["outline"],
    dependencies=[Depends(require_project_access), Depends(require_active_plan_for_project)],
)


class OutlineNodeCreate(BaseModel):
    title: str
    kind: Optional[str] = "body"
    guidance: Optional[str] = ""
    order: Optional[int] = None


def _default_outline_templates(doc_type: str, research_type: str, custom_rqs: list[str] | None = None):
    dtype = (doc_type or "skripsi").lower().strip()
    rqs = [q.strip() for q in (custom_rqs or []) if q and q.strip()][:5]
    rq_summary = " | ".join([f"({i+1}) {q}" for i, q in enumerate(rqs)]) if rqs else ""


    if dtype == "jurnal":
        return [
            {
                "order": 1,
                "kind": "abstract",
                "title": "ABSTRAK DAN ABSTRACT",
                "guidance": "ABSTRAK (Indonesia, maks 200 kata, 1 paragraf: tujuan & batasan, metode, hasil, simpulan; TANPA sitasi) + Kata Kunci (3-5 kata urut alfabet), serta ABSTRACT (Inggris, maks 200 kata, 1 paragraf, italic) + Keywords (3-5 kata urut alfabet)",
            },
            {
                "order": 2,
                "kind": "introduction",
                "title": "PENDAHULUAN",
                "guidance": "Terdiri dari dua Heading 2: (1) Latar Belakang (konteks masalah, teori relevan, studi sebelumnya, tantangan, dan research gap jelas) dan (2) Rumusan Masalah, Pertanyaan Penelitian, atau Hipotesis" + (f" ({rq_summary})" if rq_summary else ""),
            },
            {
                "order": 3,
                "kind": "methodology",
                "title": "METODE",
                "guidance": "Deskripsi desain penelitian, pendekatan, metodologi, metode pengumpulan data (survei/wawancara/studi kasus/observasi/studi literatur), subjek/objek studi, serta teknik analisis data",
            },
            {
                "order": 4,
                "kind": "discussion",
                "title": "HASIL DAN PEMBAHASAN",
                "guidance": "Penyajian hasil/temuan berbasis data (maks 6 alat bantu visual), interpretasi & implikasi temuan, perbandingan dengan literatur sebelumnya, jawaban atas rumusan masalah/tujuan, serta keterbatasan penelitian & potensi bias",
            },
            {
                "order": 5,
                "kind": "conclusion",
                "title": "SIMPULAN",
                "guidance": "Ringkasan temuan utama, signifikansi, implikasi praktis, dan rekomendasi yang melebur dalam satu bagian utuh (kesimpulan dan saran tidak dipisah, TANPA footnote)",
            },
        ]

    # SUSUNAN MAKALAH: 3 BAB (Pendahuluan, Pembahasan, Penutup ? Subbab A., B., C.)
    if dtype == "makalah":
        from backend.app.writing.prompt_rules_mixin import PromptRulesMixin
        return [
            {
                "order": 1,
                "kind": "introduction",
                "title": "BAB I PENDAHULUAN",
                "guidance": "A. Latar Belakang, B. Rumusan Masalah, C. Tujuan Penelitian",
            },
            {
                "order": 2,
                "kind": "discussion",
                "title": "BAB II PEMBAHASAN",
                "guidance": (
                    ", ".join([f"{chr(65+i)}. {PromptRulesMixin._rq_to_subheading_title(q)}" for i, q in enumerate(rqs)])
                    if rqs else
                    "A. [Judul Topik Rumusan Masalah 1 dari Bab I], B. [Judul Topik Rumusan Masalah 2 dari Bab I] (ubah kalimat tanya Rumusan Masalah menjadi judul sub-bab pernyataan tanpa awalan Pembahasan Rumusan Masalah)"
                ),
            },
            {
                "order": 3,
                "kind": "conclusion",
                "title": "BAB III PENUTUP",
                "guidance": "A. Kesimpulan, B. Saran",
            },
        ]

    # SUSUNAN SKRIPSI: 5 BAB LENGKAP (Memuat Pedoman JSON sesuai research_type)
    import json as _json, os as _os
    rtype = (research_type or "literature").lower().strip()
    pedoman_map = {
        "kualitatif": "kualitatif.json",
        "kuantitatif": "kuantitatif.json",
        "mixed": "gabungan.json",
        "gabungan": "gabungan.json",
        "literature": "literature.json",
    }
    pedoman_file = _os.path.join(
        _os.path.dirname(__file__), "..", "pedoman", "structures", pedoman_map.get(rtype, "literature.json")
    )
    if _os.path.exists(pedoman_file) and rtype in ("kualitatif", "kuantitatif", "mixed", "gabungan"):
        with open(pedoman_file, "r", encoding="utf-8") as _pf:
            pdata = _json.load(_pf)
        nodes = []
        for n in pdata.get("nodes", []):
            g = n.get("guidance", "")
            if n.get("kind") == "discussion" and rqs:
                g = g + " | Fokus Pembahasan Rumusan Masalah: " + ", ".join([f"({i+1}) {q}" for i, q in enumerate(rqs)])
            nodes.append({
                "order": n["order"],
                "kind": n["kind"],
                "title": n["title"],
                "guidance": g,
            })
        if nodes:
            return nodes

    bab3_guidance = (
        "3.1 Pendekatan dan Jenis Penelitian, 3.2 Sumber Bahan Hukum, 3.3 Teknik Pengumpulan Bahan Hukum, 3.4 Teknik Analisis Bahan Hukum"
        if rtype == "literature"
        else "3.1 Pendekatan dan Jenis Penelitian, 3.2 Lokasi dan Subjek Penelitian, 3.3 Teknik Pengumpulan Data, 3.4 Teknik Analisis Data, 3.5 Pengecekan Keabsahan Data"
    )
    return [
        {
            "order": 1,
            "kind": "introduction",
            "title": "BAB I PENDAHULUAN",
            "guidance": "1.1 Latar Belakang Masalah, 1.2 Rumusan Masalah, 1.3 Tujuan Penelitian, 1.4 Kegunaan Penelitian, 1.5 Penegasan Istilah, 1.6 Sistematika Penulisan",
        },
        {
            "order": 2,
            "kind": "literature_review",
            "title": "BAB II TINJAUAN PUSTAKA",
            "guidance": "2.1 Landasan Teori dan Konsep Utama, 2.2 Kerangka Normatif/Yuridis, 2.3 Penelitian Terdahulu yang Relevan, 2.4 Kerangka Berpikir",
        },
        {
            "order": 3,
            "kind": "methodology",
            "title": "BAB III METODE PENELITIAN",
            "guidance": bab3_guidance,
        },
        {
            "order": 4,
            "kind": "discussion",
            "title": "BAB IV HASIL PENELITIAN DAN PEMBAHASAN",
            "guidance": (
                "4.1 Paparan Data / Gambaran Umum Objek Kajian, "
                + ", ".join([f"4.{i+2} Analisis dan Pembahasan: {q}" for i, q in enumerate(rqs)])
                if rqs else
                "4.1 Paparan Data / Gambaran Umum Objek Kajian, 4.2 Analisis dan Pembahasan Rumusan Masalah Pertama, 4.3 Analisis dan Pembahasan Rumusan Masalah Kedua"
            ),
        },
        {
            "order": 5,
            "kind": "conclusion",
            "title": "BAB V PENUTUP",
            "guidance": "5.1 Kesimpulan, 5.2 Saran",
        },
    ]


@router.get("/")
def list_outline(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    nodes = (
        db.query(OutlineNode)
        .filter(OutlineNode.project_id == project_id)
        .order_by(OutlineNode.order)
        .all()
    )
    result = []
    for n in nodes:
        sec = db.query(SectionContent).filter(SectionContent.node_id == n.id).first()
        content_val = (sec.content_md or "") if sec else ""
        sec_status = getattr(sec, "status", None) if sec else None
        if not sec_status:
            sec_status = "review" if content_val.strip() else "empty"
        result.append({
            "id": n.id,
            "project_id": n.project_id,
            "order": n.order,
            "kind": n.kind,
            "title": n.title,
            "guidance": n.guidance,
            "status": sec_status,
            "content_md": content_val,
        })
    return result


@router.post("/generate")
def generate_outline(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    # Hapus outline lama proyek ini jika belum ada atau di-generate ulang
    existing_nodes = db.query(OutlineNode).filter(OutlineNode.project_id == project_id).all()
    for old_n in existing_nodes:
        db.query(SectionContent).filter(SectionContent.node_id == old_n.id).delete()
        db.delete(old_n)
    db.commit()

    user_rqs = []
    if isinstance(project.project_settings, dict):
        user_rqs = [q.strip() for q in (project.project_settings.get("research_questions") or []) if q and q.strip()][:5]
    templates = _default_outline_templates(project.doc_type, project.research_type, user_rqs)
    created = []
    for item in templates:
        node = OutlineNode(
            project_id=project_id,
            order=item["order"],
            kind=item["kind"],
            title=item["title"],
            guidance=item["guidance"],
        )
        db.add(node)
        db.flush()
        created.append({
            "id": node.id,
            "project_id": node.project_id,
            "order": node.order,
            "kind": node.kind,
            "title": node.title,
            "guidance": node.guidance,
            "status": "empty",
        })

    db.commit()
    return created


@router.post("/")
def add_outline_node(project_id: int, payload: OutlineNodeCreate, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")

    max_order = (
        db.query(OutlineNode)
        .filter(OutlineNode.project_id == project_id)
        .count()
    )
    node = OutlineNode(
        project_id=project_id,
        order=payload.order if payload.order is not None else max_order + 1,
        kind=payload.kind or "body",
        title=payload.title,
        guidance=payload.guidance or "",
    )
    db.add(node)
    db.commit()
    db.refresh(node)
    return {
        "id": node.id,
        "project_id": node.project_id,
        "order": node.order,
        "kind": node.kind,
        "title": node.title,
        "guidance": node.guidance,
        "status": "empty",
        "content_md": "",
    }


class OutlineNodeUpdate(BaseModel):
    title: Optional[str] = None
    kind: Optional[str] = None
    guidance: Optional[str] = None
    order: Optional[int] = None


@router.patch("/{node_id}")
def update_outline_node(
    project_id: int,
    node_id: int,
    payload: OutlineNodeUpdate,
    db: Session = Depends(get_db),
):
    node = db.query(OutlineNode).filter(
        OutlineNode.id == node_id,
        OutlineNode.project_id == project_id,
    ).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bagian outline tidak ditemukan")

    if payload.title is not None and payload.title.strip():
        node.title = payload.title.strip()
    if payload.kind is not None and payload.kind.strip():
        node.kind = payload.kind.strip()
    if payload.guidance is not None:
        node.guidance = payload.guidance.strip()
    if payload.order is not None:
        node.order = int(payload.order)

    db.commit()
    db.refresh(node)
    sec = db.query(SectionContent).filter(SectionContent.node_id == node.id).first()
    content_val = (sec.content_md or "") if sec else ""
    sec_status = getattr(sec, "status", None) if sec else None
    if not sec_status:
        sec_status = "review" if content_val.strip() else "empty"
    return {
        "id": node.id,
        "project_id": node.project_id,
        "order": node.order,
        "kind": node.kind,
        "title": node.title,
        "guidance": node.guidance,
        "status": sec_status,
        "content_md": content_val,
    }


@router.delete("/{node_id}")
def delete_outline_node(
    project_id: int,
    node_id: int,
    db: Session = Depends(get_db),
):
    node = db.query(OutlineNode).filter(
        OutlineNode.id == node_id,
        OutlineNode.project_id == project_id,
    ).first()
    if not node:
        raise HTTPException(status_code=404, detail="Bagian outline tidak ditemukan")

    db.query(SectionContent).filter(SectionContent.node_id == node.id).delete()
    db.delete(node)
    db.commit()

    # Rapikan ulang urutan order (1..N)
    remaining = (
        db.query(OutlineNode)
        .filter(OutlineNode.project_id == project_id)
        .order_by(OutlineNode.order, OutlineNode.id)
        .all()
    )
    for idx, n in enumerate(remaining, start=1):
        n.order = idx
    db.commit()
    return {"deleted_id": node_id, "remaining_count": len(remaining)}
