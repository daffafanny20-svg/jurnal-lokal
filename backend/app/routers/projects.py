import os
import re
import time
from typing import Optional
from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import List
from backend.app.db import get_db
from backend.app.models import Project, UserProfile
from backend.app.auth.supabase_auth import (
    assert_project_owner,
    get_current_user_optional,
    is_supabase_auth_enabled,
)
from backend.app.auth.subscription_guard import (
    require_and_record_continue_quota,
    require_and_record_project_creation_quota,
    require_custom_template_access,
    require_doc_type_access,
)
from backend.app.config import settings
from backend.app.schemas import (
    ProjectCitationManagerUpdate,
    ProjectCreate,
    ProjectResponse,
    ProjectResearchQuestionsUpdate,
    ProjectStatusUpdate,
)

router = APIRouter(prefix="/api/projects", tags=["projects"])

def _serialize_project(project: Project) -> dict:
    settings_dict = dict(project.project_settings or {})
    rqs = settings_dict.get("research_questions") or []
    return {
        "id": project.id,
        "doc_type": project.doc_type,
        "research_type": project.research_type,
        "title": project.title,
        "theme": project.theme,
        "keywords": project.keywords or [],
        "research_questions": rqs,
        "language": project.language,
        "level": project.level,
        "faculty": project.faculty,
        "author_name": project.author_name,
        "student_id": project.student_id,
        "study_program": project.study_program,
        "university": project.university,
        "city": project.city,
        "month_year": project.month_year,
        "advisor_1": project.advisor_1,
        "advisor_2": project.advisor_2,
        "course_name": settings_dict.get("course_name", ""),
        "journal_authors": settings_dict.get("journal_authors", []),
        "cover_logo": settings_dict.get("cover_logo", "uin_satu_default.png"),
        "cover_logo_size_cm": settings_dict.get("cover_logo_size_cm", 7.01),
        "citation_manager": (settings_dict.get("citation_manager") or "zotero").strip().lower(),
        "project_settings": settings_dict,
        "status": project.status,
        "created_at": project.created_at.isoformat() if getattr(project, "created_at", None) else None,
        "updated_at": project.updated_at.isoformat() if getattr(project, "updated_at", None) else None,
    }

@router.post("/", response_model=ProjectResponse)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    data = payload.model_dump()
    data["doc_type"] = "jurnal"
    require_and_record_project_creation_quota(db, current_user, "jurnal", is_continue=False)
    raw_rqs = data.pop("research_questions", []) or []
    clean_rqs = [q.strip() for q in raw_rqs if q and q.strip()][:5]
    course_name = (data.pop("course_name", "") or "").strip()
    raw_cm = (data.pop("citation_manager", None) or "").strip().lower()
    raw_j_authors = data.pop("journal_authors", None) or []
    clean_j_authors = [
        {
            "name": str(a.get("name") or "").strip(),
            "affiliation": str(a.get("affiliation") or "").strip(),
            "email": str(a.get("email") or "").strip(),
        }
        for a in raw_j_authors if isinstance(a, dict) and str(a.get("name") or "").strip()
    ]

    if current_user is not None:
        data["user_id"] = current_user.user_id
        if not (data.get("author_name") or "").strip() and current_user.full_name:
            data["author_name"] = current_user.full_name
        if not (data.get("student_id") or "").strip() and current_user.student_id:
            data["student_id"] = current_user.student_id
        if not (data.get("faculty") or "").strip() and current_user.faculty:
            data["faculty"] = current_user.faculty
        if not (data.get("study_program") or "").strip() and current_user.study_program:
            data["study_program"] = current_user.study_program
        if not (data.get("university") or "").strip() and current_user.university:
            data["university"] = current_user.university
        if not (data.get("city") or "").strip() and current_user.city:
            data["city"] = current_user.city
        if (data.get("doc_type") or "").lower().strip() == "jurnal" and not clean_j_authors and current_user.full_name:
            affil_str = ", ".join(x for x in (current_user.study_program, current_user.university) if x)
            clean_j_authors = [{
                "name": current_user.full_name,
                "affiliation": affil_str,
                "email": current_user.email or "",
            }]

    resolved_cm = raw_cm if raw_cm in ("zotero", "mendeley") else ""
    if not resolved_cm and current_user is not None:
        has_z = bool((getattr(current_user, "zotero_user_id", "") or "").strip() and (getattr(current_user, "zotero_api_key", "") or "").strip())
        has_m = bool(
            (getattr(current_user, "mendeley_profile_id", "") or "").strip()
            and ((getattr(current_user, "mendeley_access_token", "") or "").strip() or (getattr(current_user, "mendeley_refresh_token", "") or "").strip())
        )
        resolved_cm = "mendeley" if (has_m and not has_z) else "zotero"
    if not resolved_cm:
        resolved_cm = "zotero"

    project = Project(**data)
    project.project_settings = {
        "research_questions": clean_rqs,
        "course_name": course_name,
        "journal_authors": clean_j_authors,
        "cover_logo": "uin_satu_default.png",
        "cover_logo_size_cm": 7.01,
        "citation_manager": resolved_cm,
    }
    db.add(project)
    db.commit()
    db.refresh(project)
    return _serialize_project(project)

@router.get("/", response_model=List[ProjectResponse])
def list_projects(
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    if current_user is not None:
        q = db.query(Project).filter(Project.user_id == current_user.user_id)
        return [_serialize_project(p) for p in q.order_by(Project.id.desc()).all()]
    if is_supabase_auth_enabled():
        return []
    return [_serialize_project(p) for p in db.query(Project).order_by(Project.id.desc()).all()]

@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")
    assert_project_owner(project, current_user)
    return _serialize_project(project)

@router.patch("/{project_id}/research-questions", response_model=ProjectResponse)
def update_research_questions(
    project_id: int,
    payload: ProjectResearchQuestionsUpdate,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")
    assert_project_owner(project, current_user)
    clean_rqs = [q.strip() for q in (payload.research_questions or []) if q and q.strip()][:5]
    settings_dict = dict(project.project_settings or {})
    settings_dict["research_questions"] = clean_rqs
    project.project_settings = settings_dict
    db.commit()
    db.refresh(project)
    return _serialize_project(project)


@router.patch("/{project_id}/status", response_model=ProjectResponse)
def update_project_status(
    project_id: int,
    payload: ProjectStatusUpdate,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")
    assert_project_owner(project, current_user)
    raw_st = (payload.status or "").strip().lower()
    if raw_st in ("completed", "done", "selesai", "finished"):
        project.status = "completed"
    else:
        project.status = "draft"
    db.commit()
    db.refresh(project)
    return _serialize_project(project)


@router.patch("/{project_id}/citation-manager", response_model=ProjectResponse)
def update_project_citation_manager(
    project_id: int,
    payload: ProjectCitationManagerUpdate,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    """Pilih jalur reference manager eksklusif proyek: 'zotero' atau 'mendeley'."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")
    assert_project_owner(project, current_user)
    cm = (payload.citation_manager or "").strip().lower()
    if cm not in ("zotero", "mendeley"):
        raise HTTPException(status_code=400, detail="Jalur integrasi harus 'zotero' atau 'mendeley'.")
    cur_settings = dict(project.project_settings or {})
    cur_settings["citation_manager"] = cm
    project.project_settings = cur_settings
    db.commit()
    db.refresh(project)
    return _serialize_project(project)


LOGO_STORAGE_DIR = os.path.join("backend", "data", "cover_logos")


class ProjectCoverUpdate(BaseModel):
    author_name: Optional[str] = ""
    student_id: Optional[str] = ""
    course_name: Optional[str] = ""
    advisor_1: Optional[str] = ""
    advisor_2: Optional[str] = ""
    study_program: Optional[str] = ""
    faculty: Optional[str] = ""
    university: Optional[str] = ""
    city: Optional[str] = ""
    month_year: Optional[str] = ""
    cover_logo: Optional[str] = "uin_satu_default.png"
    cover_logo_size_cm: Optional[float] = 7.01


@router.get("/cover-logos/list")
def list_cover_logos():
    os.makedirs(LOGO_STORAGE_DIR, exist_ok=True)
    allowed_ext = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
    files = [
        f for f in os.listdir(LOGO_STORAGE_DIR)
        if f.lower().endswith(allowed_ext) and os.path.isfile(os.path.join(LOGO_STORAGE_DIR, f))
    ]
    # Pastikan uin_satu_default.png selalu di urutan pertama sebagai template utama
    files.sort(key=lambda x: (0 if x == "uin_satu_default.png" else 1, x.lower()))
    templates = []
    for fname in files:
        if fname == "uin_satu_default.png":
            label = "UIN Sayyid Ali Rahmatullah Tulungagung (Utama)"
        else:
            clean_name = os.path.splitext(fname)[0]
            clean_name = re.sub(r"^custom_\d+_", "", clean_name).replace("_", " ").strip()
            label = clean_name or fname
        templates.append({
            "filename": fname,
            "label": label,
            "url": f"/static/cover_logos/{fname}",
            "is_default": fname == "uin_satu_default.png",
        })
    return templates


@router.post("/cover-logos/upload")
async def upload_cover_logo(
    file: UploadFile = File(...),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    from backend.app.auth.subscription_guard import _require_authenticated_if_enabled
    _require_authenticated_if_enabled(current_user)
    os.makedirs(LOGO_STORAGE_DIR, exist_ok=True)
    raw_name = file.filename or "logo.png"
    ext = os.path.splitext(raw_name)[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
        raise HTTPException(status_code=400, detail="Format file harus berupa gambar (PNG, JPG, JPEG, WEBP, BMP, GIF).")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="File gambar kosong.")
    max_bytes = max(1, int(getattr(settings, "max_upload_mb", 15) or 15)) * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Ukuran file gambar melebihi batas maksimum {settings.max_upload_mb} MB.")

    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", os.path.splitext(raw_name)[0]).strip("_")[:40] or "logo"
    saved_name = f"custom_{int(time.time())}_{safe_stem}.png"
    saved_path = os.path.join(LOGO_STORAGE_DIR, saved_name)

    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(content)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(content)) as im:
            if im.mode not in ("RGBA", "RGB"):
                im = im.convert("RGBA")
            im.save(saved_path, "PNG")
    except Exception:
        raise HTTPException(status_code=400, detail="File gambar tidak valid atau rusak. Gunakan file PNG/JPG/WEBP asli.")

    return {
        "filename": saved_name,
        "label": safe_stem.replace("_", " "),
        "url": f"/static/cover_logos/{saved_name}",
        "templates": list_cover_logos(),
    }


@router.patch("/{project_id}/cover-settings")
def update_cover_settings(
    project_id: int,
    payload: ProjectCoverUpdate,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")
    assert_project_owner(project, current_user)

    project.author_name = (payload.author_name or "").strip() or None
    project.student_id = (payload.student_id or "").strip() or None
    project.advisor_1 = (payload.advisor_1 or "").strip() or None
    project.advisor_2 = (payload.advisor_2 or "").strip() or None
    if payload.study_program is not None:
        project.study_program = payload.study_program.strip() or None
    if payload.faculty is not None:
        project.faculty = payload.faculty.strip() or None
    if payload.university is not None:
        project.university = payload.university.strip() or None
    if payload.city is not None:
        project.city = payload.city.strip() or None
    if payload.month_year is not None:
        project.month_year = payload.month_year.strip() or None

    settings_dict = dict(project.project_settings or {})
    settings_dict["course_name"] = (payload.course_name or "").strip()
    raw_logo = os.path.basename((payload.cover_logo or "uin_satu_default.png").strip())
    if not raw_logo or raw_logo in (".", "..") or not os.path.isfile(os.path.join(LOGO_STORAGE_DIR, raw_logo)):
        raw_logo = "uin_satu_default.png"
    settings_dict["cover_logo"] = raw_logo
    try:
        sz = float(payload.cover_logo_size_cm or 7.01)
        settings_dict["cover_logo_size_cm"] = max(2.0, min(10.0, sz))
    except Exception:
        settings_dict["cover_logo_size_cm"] = 7.01

    project.project_settings = settings_dict
    db.commit()
    db.refresh(project)
    return _serialize_project(project)


class ProjectMetadataUpdate(BaseModel):
    title: Optional[str] = None
    theme: Optional[str] = None
    author_name: Optional[str] = None
    student_id: Optional[str] = None
    course_name: Optional[str] = None
    advisor_1: Optional[str] = None
    advisor_2: Optional[str] = None
    study_program: Optional[str] = None
    faculty: Optional[str] = None
    university: Optional[str] = None
    city: Optional[str] = None
    month_year: Optional[str] = None
    journal_authors: Optional[List[dict]] = None


@router.patch("/{project_id}/metadata", response_model=ProjectResponse)
def update_project_metadata(
    project_id: int,
    payload: ProjectMetadataUpdate,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")
    assert_project_owner(project, current_user)

    if payload.title is not None and payload.title.strip():
        project.title = payload.title.strip()
    if payload.theme is not None and payload.theme.strip():
        project.theme = payload.theme.strip()

    for fld in ("author_name", "student_id", "advisor_1", "advisor_2", "study_program", "faculty", "university", "city", "month_year"):
        val = getattr(payload, fld, None)
        if val is not None:
            setattr(project, fld, val.strip() or None)

    settings_dict = dict(project.project_settings or {})
    if payload.course_name is not None:
        settings_dict["course_name"] = payload.course_name.strip()

    if payload.journal_authors is not None:
        clean_j_authors = [
            {
                "name": str(a.get("name") or "").strip(),
                "affiliation": str(a.get("affiliation") or "").strip(),
                "email": str(a.get("email") or "").strip(),
            }
            for a in payload.journal_authors
            if isinstance(a, dict) and str(a.get("name") or "").strip()
        ]
        settings_dict["journal_authors"] = clean_j_authors
        if clean_j_authors:
            project.author_name = clean_j_authors[0]["name"]

    project.project_settings = settings_dict
    db.commit()
    db.refresh(project)
    return _serialize_project(project)


@router.post("/restore", response_model=ProjectResponse)
async def restore_project_from_backup(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    if current_user is None and is_supabase_auth_enabled():
        raise HTTPException(status_code=401, detail="Silakan login terlebih dahulu.")
    import json as _br_json
    from backend.app.models import (
        OutlineNode as _BrNode,
        SectionContent as _BrSec,
        Source as _BrSrc,
        ProjectSource as _BrPS,
    )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="File backup kosong.")
    max_bytes = max(1, int(getattr(settings, "max_upload_mb", 15) or 15)) * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Ukuran file backup melebihi batas maksimum {settings.max_upload_mb} MB.")
    try:
        data = _br_json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        print(f"[Restore Backup JSON Error] {exc}", flush=True)
        raise HTTPException(status_code=400, detail="File backup bukan JSON yang valid.")

    if not isinstance(data, dict) or not isinstance(data.get("project"), dict):
        raise HTTPException(status_code=400, detail="Struktur file backup tidak dikenali.")

    pinfo = data["project"]
    restored_doc_type = (pinfo.get("doc_type") or "makalah").strip().lower()
    if restored_doc_type not in ("makalah", "jurnal", "skripsi"):
        restored_doc_type = "makalah"
    require_and_record_project_creation_quota(db, current_user, restored_doc_type, is_continue=False)

    # Sanitasi ketat project_settings: cegah injeksi path file lokal server (base_draft_path, cover_logo traversal, research_inputs path)
    raw_ps = pinfo.get("project_settings") if isinstance(pinfo.get("project_settings"), dict) else {}
    safe_logo = os.path.basename(str(raw_ps.get("cover_logo") or "uin_satu_default.png").strip())
    if not safe_logo or safe_logo in (".", "..") or not os.path.isfile(os.path.join(LOGO_STORAGE_DIR, safe_logo)):
        safe_logo = "uin_satu_default.png"
    try:
        safe_logo_sz = max(2.0, min(10.0, float(raw_ps.get("cover_logo_size_cm") or 7.01)))
    except Exception:
        safe_logo_sz = 7.01
    raw_cm = str(raw_ps.get("citation_manager") or "zotero").strip().lower()
    safe_cm = raw_cm if raw_cm in ("zotero", "mendeley") else "zotero"
    safe_rqs = [str(q).strip() for q in (raw_ps.get("research_questions") or []) if str(q).strip()][:5]
    safe_j_authors = [
        {
            "name": str(a.get("name") or "").strip(),
            "affiliation": str(a.get("affiliation") or "").strip(),
            "email": str(a.get("email") or "").strip(),
        }
        for a in (raw_ps.get("journal_authors") or [])
        if isinstance(a, dict) and str(a.get("name") or "").strip()
    ]
    safe_project_settings = {
        "research_questions": safe_rqs,
        "course_name": str(raw_ps.get("course_name") or "").strip()[:200],
        "journal_authors": safe_j_authors,
        "cover_logo": safe_logo,
        "cover_logo_size_cm": safe_logo_sz,
        "citation_manager": safe_cm,
    }

    new_proj = Project(
        user_id=current_user.user_id if current_user is not None else None,
        doc_type=restored_doc_type,
        research_type=pinfo.get("research_type"),
        title=(pinfo.get("title") or "Proyek Dipulihkan").strip(),
        theme=(pinfo.get("theme") or "").strip(),
        keywords=pinfo.get("keywords") if isinstance(pinfo.get("keywords"), list) else [],
        language=pinfo.get("language") or "id",
        level=pinfo.get("level") or "S1",
        faculty=pinfo.get("faculty"),
        author_name=pinfo.get("author_name"),
        student_id=pinfo.get("student_id"),
        study_program=pinfo.get("study_program"),
        university=pinfo.get("university"),
        city=pinfo.get("city"),
        month_year=pinfo.get("month_year"),
        advisor_1=pinfo.get("advisor_1"),
        advisor_2=pinfo.get("advisor_2"),
        status="completed" if (pinfo.get("status") or "").strip().lower() == "completed" else "draft",
        project_settings=safe_project_settings,
    )
    db.add(new_proj)
    db.flush()

    # Pulihkan Outline & Isi Bab
    for idx, n_item in enumerate(data.get("outline") or [], start=1):
        if not isinstance(n_item, dict):
            continue
        node = _BrNode(
            project_id=new_proj.id,
            order=n_item.get("order") or idx,
            kind=n_item.get("kind") or "body",
            title=n_item.get("title") or f"Bagian {idx}",
            guidance=n_item.get("guidance") or "",
        )
        db.add(node)
        db.flush()

        sec_info = n_item.get("section")
        if isinstance(sec_info, dict) and (sec_info.get("content_md") or "").strip():
            sec = _BrSec(
                node_id=node.id,
                content_md=sec_info.get("content_md") or "",
                status=sec_info.get("status") or "edited",
                version=int(sec_info.get("version") or 1),
                model_used=sec_info.get("model_used"),
                warnings=sec_info.get("warnings") if isinstance(sec_info.get("warnings"), list) else [],
            )
            db.add(sec)

    # Pulihkan Daftar Sumber Referensi (sanitasi path file lokal & tangani duplikasi DOI agar tidak 500 IntegrityError)
    linked_source_ids = set()
    for s_item in (data.get("sources") or []):
        if not isinstance(s_item, dict) or not (s_item.get("title") or "").strip():
            continue
        clean_doi = (str(s_item.get("doi") or "").strip()) or None
        existing_src = db.query(_BrSrc).filter(_BrSrc.doi == clean_doi).first() if clean_doi else None
        if existing_src is not None:
            src = existing_src
        else:
            raw_src = dict(s_item.get("raw") or {}) if isinstance(s_item.get("raw"), dict) else {}
            for _bad_k in ("saved_path", "local_file", "file_path", "zotero_by_user", "mendeley_by_user"):
                raw_src.pop(_bad_k, None)
            flags_src = dict(s_item.get("flags") or {}) if isinstance(s_item.get("flags"), dict) else {}
            flags_src.pop("local_file", None)
            flags_src.pop("saved_path", None)

            src = _BrSrc(
                title=s_item.get("title"),
                authors=s_item.get("authors") if isinstance(s_item.get("authors"), list) else [],
                year=s_item.get("year"),
                type=s_item.get("type") or "journal-article",
                venue=s_item.get("venue"),
                volume=s_item.get("volume"),
                issue=s_item.get("issue"),
                pages=s_item.get("pages"),
                publisher=s_item.get("publisher"),
                city=s_item.get("city"),
                doi=clean_doi,
                url=s_item.get("url"),
                oa_url=s_item.get("oa_url"),
                abstract=s_item.get("abstract"),
                language=s_item.get("language") or "id",
                origin_db=s_item.get("origin_db") or "backup_restore",
                raw=raw_src,
                flags=flags_src,
            )
            db.add(src)
            db.flush()

        if src.id in linked_source_ids:
            continue
        linked_source_ids.add(src.id)
        ps = _BrPS(
            project_id=new_proj.id,
            source_id=src.id,
            state=s_item.get("state") or "selected",
        )
        db.add(ps)

    db.commit()
    db.refresh(new_proj)
    return _serialize_project(new_proj)


@router.get("/{project_id}/backup")
def backup_project_json(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    if current_user is None and is_supabase_auth_enabled():
        raise HTTPException(status_code=401, detail="Silakan login terlebih dahulu.")
    import json as _br_json
    from datetime import datetime as _br_dt
    from fastapi.responses import Response as _BrResponse
    from backend.app.models import (
        OutlineNode as _BrNode,
        SectionContent as _BrSec,
        Source as _BrSrc,
        ProjectSource as _BrPS,
    )

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")
    assert_project_owner(project, current_user)

    nodes = (
        db.query(_BrNode)
        .filter(_BrNode.project_id == project_id)
        .order_by(_BrNode.order, _BrNode.id)
        .all()
    )
    outline_payload = []
    for n in nodes:
        sec = db.query(_BrSec).filter(_BrSec.node_id == n.id).first()
        outline_payload.append({
            "order": n.order,
            "kind": n.kind,
            "title": n.title,
            "guidance": n.guidance,
            "section": {
                "content_md": sec.content_md or "",
                "status": sec.status or "edited",
                "version": sec.version or 1,
                "model_used": sec.model_used,
                "warnings": sec.warnings or [],
            } if sec else None,
        })

    ps_rows = (
        db.query(_BrPS, _BrSrc)
        .join(_BrSrc, _BrPS.source_id == _BrSrc.id)
        .filter(_BrPS.project_id == project_id)
        .all()
    )
    sources_payload = []
    for ps, s in ps_rows:
        sources_payload.append({
            "state": ps.state or "selected",
            "title": s.title,
            "authors": s.authors or [],
            "year": s.year,
            "type": s.type,
            "venue": s.venue,
            "volume": s.volume,
            "issue": s.issue,
            "pages": s.pages,
            "publisher": s.publisher,
            "city": s.city,
            "doi": s.doi,
            "url": s.url,
            "oa_url": s.oa_url,
            "abstract": s.abstract,
            "language": s.language,
            "origin_db": s.origin_db,
            "raw": s.raw if isinstance(s.raw, dict) else {},
            "flags": getattr(s, "flags", None) if isinstance(getattr(s, "flags", None), dict) else {},
        })

    backup_obj = {
        "schema_version": "1.0",
        "exported_at": _br_dt.now().isoformat(),
        "project": {
            "doc_type": project.doc_type,
            "research_type": project.research_type,
            "title": project.title,
            "theme": project.theme,
            "keywords": project.keywords or [],
            "language": project.language,
            "level": project.level,
            "faculty": project.faculty,
            "author_name": project.author_name,
            "student_id": project.student_id,
            "study_program": project.study_program,
            "university": project.university,
            "city": project.city,
            "month_year": project.month_year,
            "advisor_1": project.advisor_1,
            "advisor_2": project.advisor_2,
            "status": project.status,
            "project_settings": project.project_settings if isinstance(project.project_settings, dict) else {},
        },
        "outline": outline_payload,
        "sources": sources_payload,
    }

    safe_title = re.sub(r"[^a-zA-Z0-9_-]+", "_", (project.title or f"proyek_{project_id}")).strip("_")[:45] or f"proyek_{project_id}"
    fname = f"backup_skripsiku_{project_id}_{safe_title}.json"
    return _BrResponse(
        content=_br_json.dumps(backup_obj, ensure_ascii=False, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.delete("/{project_id}")
def delete_project_endpoint(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan")
    assert_project_owner(project, current_user)
    db.delete(project)
    db.commit()
    return {"status": "deleted", "project_id": project_id}


@router.post("/continue-from-draft")
async def continue_project_from_draft(
    doc_type: str = Form("makalah"),
    title: str = Form(""),
    theme: str = Form(""),
    file: UploadFile = File(...),
    template_file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    from backend.app.models import OutlineNode, SectionContent
    from backend.app.services.draft_continuation import extract_style_profile_from_docx, parse_existing_draft

    dt = (doc_type or "makalah").strip().lower()
    if dt not in ("makalah", "jurnal", "skripsi"):
        raise HTTPException(status_code=400, detail="Jenis dokumen harus makalah, jurnal, atau skripsi.")

    require_and_record_continue_quota(db, current_user, dt)
    if template_file is not None and template_file.filename:
        require_custom_template_access(db, current_user)

    orig_name = file.filename or "draf.docx"
    ext = os.path.splitext(orig_name)[1].lower()
    if ext not in (".docx", ".pdf"):
        raise HTTPException(status_code=400, detail="File draf harus berformat .docx atau .pdf.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="File draf kosong.")
    max_bytes = max(1, int(getattr(settings, "max_upload_mb", 15) or 15)) * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Ukuran file melebihi batas maksimum {settings.max_upload_mb} MB.")

    parsed = parse_existing_draft(raw_bytes, ext, dt)
    final_title = (title or "").strip() or parsed["detected_title"] or "Naskah Lanjutan"
    final_theme = (theme or "").strip() or final_title

    custom_style = None
    if template_file is not None and template_file.filename:
        t_ext = os.path.splitext(template_file.filename)[1].lower()
        if t_ext != ".docx":
            raise HTTPException(status_code=400, detail="Contoh format/pedoman harus berformat .docx.")
        t_bytes = await template_file.read()
        if len(t_bytes) > max_bytes:
            raise HTTPException(status_code=413, detail="Ukuran file contoh format terlalu besar.")
        if t_bytes:
            custom_style = extract_style_profile_from_docx(t_bytes)

    proj_kwargs = {
        "doc_type": dt,
        "research_type": "literature",
        "title": final_title,
        "theme": final_theme,
        "keywords": [],
    }
    if current_user is not None:
        proj_kwargs.update({
            "user_id": current_user.user_id,
            "author_name": current_user.full_name,
            "student_id": current_user.student_id,
            "faculty": current_user.faculty,
            "study_program": current_user.study_program,
            "university": current_user.university,
            "city": current_user.city,
        })

    project = Project(**proj_kwargs)
    db.add(project)
    db.commit()
    db.refresh(project)

    base_draft_path = ""
    if ext == ".docx":
        assets_dir = os.path.join("backend", "data", "project_assets")
        os.makedirs(assets_dir, exist_ok=True)
        base_draft_path = os.path.join(assets_dir, f"base_draft_{project.id}.docx")
        with open(base_draft_path, "wb") as f_out:
            f_out.write(raw_bytes)

    settings_dict = {
        "research_questions": parsed.get("detected_research_questions") or [],
        "continuation_mode": ext == ".docx",
        "base_draft_path": base_draft_path,
        "locked_original_titles": parsed["completed_titles"],
        "cover_logo": "uin_satu_default.png",
        "cover_logo_size_cm": 7.01,
    }
    if custom_style:
        settings_dict["custom_style_profile"] = custom_style
    project.project_settings = settings_dict

    detected_rqs = parsed.get("detected_research_questions") or []
    for idx, ch in enumerate(parsed["chapters"], start=1):
        ch_guidance = ch["guidance"]
        if not ch["locked"] and detected_rqs:
            up_t = ch["title"].upper()
            if "PEMBAHASAN" in up_t:
                letters = "ABCDE"
                rq_lines = "\n".join(
                    f"- Sub-bab {letters[i]}. Pembahasan mendalam menjawab Rumusan Masalah {i+1}: {rq}"
                    for i, rq in enumerate(detected_rqs[:5])
                )
                ch_guidance = f"{ch_guidance}\nWAJIB selaras dengan Judul '{final_title}' dan jawab secara berurutan seluruh Rumusan Masalah dari BAB I:\n{rq_lines}"
            elif "PENUTUP" in up_t or "SIMPULAN" in up_t:
                rq_summary = "; ".join(f"({i+1}) {rq}" for i, rq in enumerate(detected_rqs[:5]))
                ch_guidance = f"{ch_guidance}\nSimpulan WAJIB menjawab seluruh {len(detected_rqs)} Rumusan Masalah dari BAB I: {rq_summary}"

        node = OutlineNode(
            project_id=project.id,
            order=idx,
            numbering_style="roman",
            title=ch["title"],
            kind="chapter",
            guidance=ch_guidance,
            target_words=ch["target_words"],
            locked=bool(ch["locked"]),
        )
        db.add(node)
        db.flush()
        db.add(
            SectionContent(
                node_id=node.id,
                content_md=ch["content_md"],
                status=ch["status"],
                version=1,
                model_used="user_original_draft" if ch["is_user_original"] else None,
            )
        )

    db.commit()
    db.refresh(project)
    return {
        "status": "success",
        "project": _serialize_project(project),
        "detection": {
            "detected_title": final_title,
            "completed_titles": parsed["completed_titles"],
            "pending_titles": parsed["pending_titles"],
            "detected_research_questions": detected_rqs,
            "preserve_original_docx": ext == ".docx",
            "custom_style_summary": custom_style.get("summary") if custom_style else "",
        },
    }


@router.post("/{project_id}/custom-template")
async def upload_custom_style_template(
    project_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    from backend.app.auth.subscription_guard import resolve_effective_plan
    from backend.app.llm.client import can_user_use_ultra_premium
    from backend.app.services.draft_continuation import (
        analyze_custom_template_with_weize,
        extract_style_profile_from_docx,
    )

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")
    assert_project_owner(project, current_user)
    require_custom_template_access(db, current_user)

    fname = file.filename or "contoh.docx"
    if not fname.lower().endswith(".docx"):
        raise HTTPException(status_code=400, detail="Contoh format/pedoman wajib berformat .docx.")
    raw_bytes = await file.read()
    max_bytes = max(1, int(getattr(settings, "max_upload_mb", 15) or 15)) * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Ukuran file melebihi batas maksimum {settings.max_upload_mb} MB.")

    profile = extract_style_profile_from_docx(raw_bytes)
    effective_user = resolve_effective_plan(db, current_user) if current_user is not None else None
    if can_user_use_ultra_premium(effective_user):
        ai_analysis = await analyze_custom_template_with_weize(raw_bytes, doc_type=project.doc_type or "skripsi")
        if ai_analysis:
            profile["ai_format_analysis"] = ai_analysis

    settings_dict = dict(project.project_settings or {})
    settings_dict["custom_style_profile"] = profile
    project.project_settings = settings_dict
    db.commit()
    db.refresh(project)
    return {
        "status": "success",
        "profile": profile,
        "ai_format_analyzed": bool(profile.get("ai_format_analysis")),
    }
