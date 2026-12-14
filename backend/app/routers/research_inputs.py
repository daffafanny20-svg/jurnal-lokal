import os
import re
import uuid
import base64
import asyncio
from datetime import datetime
from typing import Optional, List, Dict, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from backend.app.db import get_db
from backend.app.models import Project, Source, ProjectSource, UserProfile
from backend.app.citations.zotero_web import build_zotero_client_for_user, persist_zotero_keys_for_user
from backend.app.citations.mendeley_web import build_mendeley_client_for_user, persist_mendeley_ids_for_user
from backend.app.llm.client import LLMClient
from backend.app.services.stats import run_skripsi_statistical_analysis, generate_skripsi_charts, generate_academic_diagram

from backend.app.auth.supabase_auth import get_current_user_optional, require_active_plan_for_project, require_project_access
from backend.app.config import settings

router = APIRouter(
    prefix="/api/projects/{project_id}/research-inputs",
    tags=["research-inputs"],
    dependencies=[Depends(require_project_access), Depends(require_active_plan_for_project)],
)


def _check_upload_size(raw: bytes) -> None:
    if not raw:
        raise HTTPException(status_code=400, detail="File yang diunggah kosong.")
    max_bytes = max(1, int(getattr(settings, "max_upload_mb", 15) or 15)) * 1024 * 1024
    if len(raw) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Ukuran file melebihi batas maksimum {settings.max_upload_mb} MB.",
        )

ASSETS_ROOT = os.path.join("backend", "data", "project_assets")
os.makedirs(ASSETS_ROOT, exist_ok=True)


def _get_project_or_404(project_id: int, db: Session) -> Project:
    proj = db.query(Project).filter(Project.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")
    return proj


def _get_inputs_list(project: Project) -> List[Dict[str, Any]]:
    settings_dict = dict(project.project_settings or {})
    return list(settings_dict.get("research_inputs") or [])


def _save_inputs_list(project: Project, items: List[Dict[str, Any]], db: Session) -> None:
    settings_dict = dict(project.project_settings or {})
    settings_dict["research_inputs"] = items
    project.project_settings = settings_dict
    flag_modified(project, "project_settings")
    db.commit()
    db.refresh(project)


def _df_to_descriptive_md(df) -> str:
    num_df = df.select_dtypes(include="number")
    if num_df.empty:
        return "_Tidak ditemukan kolom numerik untuk statistik deskriptif._"
    lines = [
        "| Variabel | N | Mean (Rata-rata) | Std. Deviasi | Minimum | Maksimum |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for col in num_df.columns[:12]:
        s = num_df[col].dropna()
        if len(s) == 0:
            continue
        lines.append(
            f"| {col} | {len(s)} | {s.mean():.3f} | {s.std(ddof=1) if len(s) > 1 else 0.0:.3f} | {s.min():.3f} | {s.max():.3f} |"
        )
    return "\n".join(lines)


def _run_hypothesis_test(df, test_type: str, x_col: Optional[str], y_col: Optional[str], alpha: float = 0.05) -> Dict[str, Any]:
    """Menjalankan analisis statistik skripsi lengkap (statsmodels & pingouin) dengan fallback aman."""
    try:
        return run_skripsi_statistical_analysis(df, test_type=test_type, x_col=x_col, y_col=y_col, alpha=alpha)
    except Exception as exc:
        return {
            "test_type": test_type,
            "summary": f"Gagal menjalankan uji statistik ({exc}).",
            "table_md": "",
            "decision": f"Error analisis: {exc}",
        }


def _transcribe_audio_noscribe_pipeline(file_path: str, language: str = "id", model_size: str = "base") -> Dict[str, Any]:
    """Pipeline transkripsi lokal berbasis faster-whisper (mesin inti noScribe) dengan VAD & timestamp."""
    from faster_whisper import WhisperModel

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(
        file_path,
        language=language or "id",
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=600),
    )

    lines = []
    raw_texts = []
    prev_end = 0.0
    speaker_idx = 1
    for seg in segments:
        txt = (seg.text or "").strip()
        if not txt:
            continue
        if prev_end > 0 and (seg.start - prev_end) >= 1.8:
            speaker_idx = 2 if speaker_idx == 1 else 1
        prev_end = seg.end
        m1, s1 = divmod(int(seg.start), 60)
        m2, s2 = divmod(int(seg.end), 60)
        ts = f"[{m1:02d}:{s1:02d} - {m2:02d}:{s2:02d}]"
        lines.append(f"{ts} **Pembicara {speaker_idx}:** {txt}")
        raw_texts.append(txt)

    return {
        "language": getattr(info, "language", language),
        "duration_sec": round(float(getattr(info, "duration", 0.0)), 1),
        "transcript_md": "\n\n".join(lines) if lines else "_Tidak ada suara terdeteksi pada rekaman._",
        "plain_text": " ".join(raw_texts),
        "segments_count": len(lines),
    }


async def _describe_image_vision(file_path: str, mime_type: str, user_caption: str) -> str:
    try:
        with open(file_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        llm = LLMClient(purpose="writing")
        payload = {
            "model": llm.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                f"Anda asisten peneliti skripsi. Buat deskripsi akademik ringkas (2-3 kalimat, Bahasa Indonesia formal) "
                                f"untuk gambar lampiran penelitian ini. Keterangan dari peneliti: '{user_caption or 'Lampiran Dokumentasi Penelitian'}'."
                            ),
                        },
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                    ],
                }
            ],
            "max_tokens": 220,
        }
        headers = {"Authorization": f"Bearer {llm.api_key}", "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=25.0) as client:
            r = await client.post(f"{llm.base_url.rstrip('/')}/chat/completions", json=payload, headers=headers)
            if r.status_code == 200:
                content = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
                if content:
                    return content
    except Exception:
        pass
    return user_caption or "Dokumentasi lampiran penelitian lapangan yang diunggah oleh peneliti."


@router.get("/")
def list_research_inputs(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(project_id, db)
    return {
        "project_id": project.id,
        "research_type": project.research_type or "literature",
        "items": _get_inputs_list(project),
    }


@router.post("/data")
async def upload_and_analyze_data(
    project_id: int,
    file: UploadFile = File(...),
    test_type: str = Form("regression"),
    x_col: Optional[str] = Form(None),
    y_col: Optional[str] = Form(None),
    label: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    import pandas as pd

    project = _get_project_or_404(project_id, db)
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".csv", ".xlsx", ".xls"):
        raise HTTPException(status_code=400, detail="Format data harus .csv, .xlsx, atau .xls.")

    proj_dir = os.path.join(ASSETS_ROOT, str(project_id))
    os.makedirs(proj_dir, exist_ok=True)
    item_id = uuid.uuid4().hex[:10]
    save_name = f"data_{item_id}{ext}"
    save_path = os.path.join(proj_dir, save_name)

    content = await file.read()
    _check_upload_size(content)
    with open(save_path, "wb") as f:
        f.write(content)

    try:
        df = pd.read_csv(save_path) if ext == ".csv" else pd.read_excel(save_path)
    except Exception as e:
        print(f"[ResearchData Read Error] {e}", flush=True)
        raise HTTPException(status_code=400, detail="Gagal membaca file data. Pastikan file CSV/Excel tidak rusak.")

    desc_md = _df_to_descriptive_md(df)
    hyp = _run_hypothesis_test(df, test_type, x_col, y_col)
    charts = generate_skripsi_charts(df, hyp, proj_dir, project_id, item_id)
    charts_md = "\n\n".join(c["markdown"] for c in charts) if charts else ""
    numeric_cols = list(df.select_dtypes(include="number").columns)

    title_lbl = (label or file.filename or "Dataset Penelitian").strip()
    markdown_block = (
        f"#### Tabel Statistik Deskriptif: {title_lbl}\n\n{desc_md}\n\n"
        f"#### Hasil Uji Hipotesis ({hyp.get('test_type', test_type).upper()})\n\n"
        f"{hyp.get('table_md', '')}\n\n"
        f"**Keputusan Statistik:** {hyp.get('decision', '')}"
        + (f"\n\n#### Visualisasi Grafik Ilmiah\n\n{charts_md}" if charts_md else "")
    )

    entry = {
        "id": item_id,
        "kind": "data",
        "label": title_lbl,
        "filename": file.filename,
        "file_path": save_path,
        "rows": int(len(df)),
        "columns": [str(c) for c in df.columns],
        "numeric_columns": [str(c) for c in numeric_cols],
        "hypothesis": hyp,
        "charts": charts,
        "markdown": markdown_block,
        "created_at": datetime.utcnow().isoformat(),
    }

    items = _get_inputs_list(project)
    items.append(entry)
    _save_inputs_list(project, items, db)
    return entry


class ReanalyzeRequest(BaseModel):
    test_type: str = "regression"
    x_col: Optional[str] = None
    y_col: Optional[str] = None


@router.post("/data/{item_id}/analyze")
def reanalyze_dataset(project_id: int, item_id: str, payload: ReanalyzeRequest, db: Session = Depends(get_db)):
    import pandas as pd

    project = _get_project_or_404(project_id, db)
    items = _get_inputs_list(project)
    target = next((it for it in items if it.get("id") == item_id and it.get("kind") == "data"), None)
    if not target:
        raise HTTPException(status_code=404, detail="Dataset tidak ditemukan.")

    fpath = target.get("file_path", "")
    if not os.path.exists(fpath):
        raise HTTPException(status_code=404, detail="Berkas dataset fisik tidak ditemukan di server.")

    df = pd.read_csv(fpath) if fpath.lower().endswith(".csv") else pd.read_excel(fpath)
    desc_md = _df_to_descriptive_md(df)
    hyp = _run_hypothesis_test(df, payload.test_type, payload.x_col, payload.y_col)
    proj_dir = os.path.join(ASSETS_ROOT, str(project_id))
    charts = generate_skripsi_charts(df, hyp, proj_dir, project_id, item_id)
    charts_md = "\n\n".join(c["markdown"] for c in charts) if charts else ""

    target["hypothesis"] = hyp
    target["charts"] = charts
    target["markdown"] = (
        f"#### Tabel Statistik Deskriptif: {target.get('label')}\n\n{desc_md}\n\n"
        f"#### Hasil Uji Hipotesis ({hyp.get('test_type', payload.test_type).upper()})\n\n"
        f"{hyp.get('table_md', '')}\n\n"
        f"**Keputusan Statistik:** {hyp.get('decision', '')}"
        + (f"\n\n#### Visualisasi Grafik Ilmiah\n\n{charts_md}" if charts_md else "")
    )
    _save_inputs_list(project, items, db)
    return target


def _format_indonesian_date(raw_date: str) -> tuple[str, Optional[int]]:
    raw = (raw_date or "").strip()
    if not raw:
        now = datetime.now()
        bulan = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
                 "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
        return f"{now.day} {bulan[now.month]} {now.year}", now.year
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", raw)
    if m:
        yr, mo, dy = int(m.group(1)), int(m.group(2)), int(m.group(3))
        bulan = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
                 "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
        mo_name = bulan[mo] if 1 <= mo <= 12 else str(mo)
        return f"{dy} {mo_name} {yr}", yr
    m_yr = re.search(r"(\d{4})", raw)
    return raw, (int(m_yr.group(1)) if m_yr else datetime.now().year)


def _split_person_name(full_name: str) -> List[Dict[str, str]]:
    clean = re.sub(r"\s+", " ", (full_name or "").strip())
    if not clean:
        return [{"given": "", "family": "Informan Wawancara"}]
    parts = clean.split(" ")
    if len(parts) == 1:
        return [{"given": "", "family": parts[0]}]
    return [{"given": " ".join(parts[:-1]), "family": parts[-1]}]


@router.post("/audio")
async def upload_and_transcribe_audio(
    project_id: int,
    file: UploadFile = File(...),
    informant: str = Form("Informan Wawancara"),
    informant_role: str = Form(""),
    interview_date: str = Form(""),
    interview_time: str = Form(""),
    interview_place: str = Form(""),
    sync_zotero: bool = Form(True),
    language: str = Form("id"),
    model_size: str = Form("base"),
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    project = _get_project_or_404(project_id, db)
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".webm"):
        raise HTTPException(status_code=400, detail="Format audio harus .mp3, .wav, .m4a, .ogg, .flac, atau .webm.")

    proj_dir = os.path.join(ASSETS_ROOT, str(project_id))
    os.makedirs(proj_dir, exist_ok=True)
    item_id = uuid.uuid4().hex[:10]
    save_name = f"audio_{item_id}{ext}"
    save_path = os.path.join(proj_dir, save_name)

    raw_audio = await file.read()
    _check_upload_size(raw_audio)
    with open(save_path, "wb") as f:
        f.write(raw_audio)

    try:
        res = await asyncio.to_thread(_transcribe_audio_noscribe_pipeline, save_path, language, model_size)
    except Exception as e:
        print(f"[Audio Transcribe Error] {e}", flush=True)
        raise HTTPException(status_code=500, detail="Transkripsi audio gagal diproses. Pastikan layanan transkripsi tersedia.")

    inf_name = (informant or "").strip() or "Informan Wawancara"
    inf_role = (informant_role or "").strip()
    date_id, year_int = _format_indonesian_date(interview_date)
    time_clean = (interview_time or "").strip()
    place_clean = (interview_place or "").strip()

    # Format judul wawancara & lokasi untuk tipe newspaperArticle Zotero
    citation_title = f"Wawancara Pribadi ({inf_role})" if inf_role else "Wawancara Pribadi"
    date_time_str = f"{date_id}, Pukul {time_clean}" if time_clean else date_id
    venue_str = place_clean or "Lokasi Penelitian"
    footnote_preview = f'{inf_name}, "{citation_title}," *{venue_str}*, {date_time_str}.'

    # Simpan sebagai Source proyek + Sinkron ke Zotero (format newspaperArticle)
    source_id_saved = None
    zotero_sync_info: Dict[str, Any] = {"status": "skipped", "detail": "Sinkronisasi Zotero tidak dicentang."}

    if sync_zotero:
        excerpt_txt = (res.get("plain_text") or "")[:1500]
        excerpt_txt = (res.get("plain_text") or "")[:1500]
        src_obj = Source(
            title=citation_title,
            authors=_split_person_name(inf_name),
            year=year_int,
            type="newspaper-article",
            venue=venue_str,
            city=place_clean or None,
            abstract=excerpt_txt or f"Sumber wawancara bawaan penulis: {citation_title}.",
            language=language or "id",
            cited_by_count=0,
            origin_db="user_manual",
            external_id=f"user_manual_{item_id}",
            flags={
                "user_provided": True,
                "full_text_ready": bool(excerpt_txt),
                "is_interview": True,
                "informant_name": inf_name,
                "informant_role": inf_role,
                "interview_date": interview_date,
                "interview_date_display": date_time_str,
                "interview_time": time_clean,
                "interview_place": place_clean,
            },
            raw={
                "user_provided": True,
                "excerpt": excerpt_txt,
                "audio_item_id": item_id,
                "filename": file.filename,
            },
        )
        db.add(src_obj)
        db.flush()

        ps_obj = ProjectSource(
            project_id=project_id,
            source_id=src_obj.id,
            state="selected",
            role="data",
            relevance_score=1.0,
            llm_reason="Sumber bawaan penulis (input manual)",
            user_note=f"Wawancara dengan {inf_name} ({date_time_str}, {venue_str})",
        )
        db.add(ps_obj)
        db.commit()
        db.refresh(src_obj)
        source_id_saved = src_obj.id

        proj_cm = str((proj.project_settings or {}).get("citation_manager") or "zotero").strip().lower()
        if proj_cm == "mendeley":
            mclient = build_mendeley_client_for_user(current_user, db=db)
            if not mclient.is_configured:
                zotero_sync_info = {
                    "status": "local_only",
                    "target": "mendeley",
                    "detail": "Tersimpan sebagai sumber Footnote proyek. Sambungkan akun Mendeley Anda di Pengaturan Profil untuk sinkronisasi otomatis.",
                }
            else:
                mres = await mclient.push_sources([src_obj], deduplicate=True)
                persist_mendeley_ids_for_user(
                    db,
                    [src_obj],
                    mclient.profile_id,
                    mres.get("item_ids_by_source_id") or {},
                )
                if mres.get("ok"):
                    m_ids = mres.get("created_ids") or []
                    zotero_sync_info = {
                        "status": "synced",
                        "target": "mendeley",
                        "keys": m_ids,
                        "detail": f"Tersinkron ke Mendeley (newspaper_article){' [ID: ' + m_ids[0][:8] + '...]' if m_ids else ''}.",
                    }
                else:
                    zotero_sync_info = {
                        "status": "error",
                        "target": "mendeley",
                        "detail": "; ".join(mres.get("errors") or ["Gagal mengirim ke Mendeley."]),
                    }
        else:
            zclient = build_zotero_client_for_user(current_user)
            if not zclient.is_configured:
                zotero_sync_info = {
                    "status": "local_only",
                    "target": "zotero",
                    "detail": "Tersimpan sebagai sumber Footnote proyek. Sambungkan akun Zotero Anda di menu Pengaturan Profil untuk sinkronisasi otomatis.",
                }
            else:
                zres = await zclient.push_sources([src_obj], deduplicate=True)
                persist_zotero_keys_for_user(
                    db,
                    [src_obj],
                    zclient.user_id,
                    zres.get("item_keys_by_source_id") or {},
                )
                if zres.get("ok"):
                    keys = zres.get("created_keys") or []
                    if keys:
                        raw_cur = dict(src_obj.raw or {})
                        raw_cur["zotero"] = {
                            "key": keys[0],
                            "zotero_item_key": keys[0],
                            "user_id": zclient.user_id,
                            "itemType": "newspaperArticle",
                        }
                        src_obj.raw = raw_cur
                        db.commit()
                    zotero_sync_info = {
                        "status": "synced",
                        "target": "zotero",
                        "keys": keys,
                        "detail": f"Tersinkron ke Zotero (newspaperArticle){' [Key: ' + keys[0] + ']' if keys else ''}.",
                    }
                else:
                    zotero_sync_info = {
                        "status": "error",
                        "target": "zotero",
                        "detail": "; ".join(zres.get("errors") or ["Gagal mengirim ke Zotero."]),
                    }

    title_lbl = f"Transkrip Wawancara: {inf_name}" + (f" ({inf_role})" if inf_role else "")
    md_block = (
        f"#### {title_lbl}\n"
        f"*Berkas:* `{file.filename}` | *Durasi:* {res['duration_sec']} dtk | "
        f"*Tanggal & Waktu:* {date_time_str} | *Tempat:* {venue_str} | *Sitasi:* {footnote_preview}\n\n"
        f"{res['transcript_md']}"
    )

    entry = {
        "id": item_id,
        "kind": "audio",
        "label": title_lbl,
        "informant": inf_name,
        "informant_role": inf_role,
        "interview_date": interview_date,
        "interview_date_display": date_time_str,
        "interview_time": time_clean,
        "interview_place": place_clean,
        "footnote_preview": footnote_preview,
        "source_id": source_id_saved,
        "zotero_sync": zotero_sync_info,
        "filename": file.filename,
        "duration_sec": res["duration_sec"],
        "segments_count": res["segments_count"],
        "markdown": md_block,
        "created_at": datetime.utcnow().isoformat(),
    }

    items = _get_inputs_list(project)
    items.append(entry)
    _save_inputs_list(project, items, db)
    return entry


@router.post("/image")
async def upload_attachment_image(
    project_id: int,
    file: UploadFile = File(...),
    caption: str = Form(""),
    db: Session = Depends(get_db),
):
    project = _get_project_or_404(project_id, db)
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        raise HTTPException(status_code=400, detail="Format gambar harus .jpg, .jpeg, .png, atau .webp.")

    proj_dir = os.path.join(ASSETS_ROOT, str(project_id))
    os.makedirs(proj_dir, exist_ok=True)
    item_id = uuid.uuid4().hex[:10]
    save_name = f"img_{item_id}{ext}"
    save_path = os.path.join(proj_dir, save_name)

    raw_img = await file.read()
    _check_upload_size(raw_img)
    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(raw_img)) as probe:
            probe.verify()
    except Exception:
        raise HTTPException(status_code=400, detail="File gambar tidak valid atau rusak. Unggah JPG, PNG, atau WEBP asli.")

    with open(save_path, "wb") as f:
        f.write(raw_img)

    mime_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    ai_desc = await _describe_image_vision(save_path, mime_map.get(ext, "image/jpeg"), caption.strip())
    public_url = f"/static/project_assets/{project_id}/{save_name}"
    title_lbl = (caption.strip() or file.filename or "Lampiran Gambar Penelitian")

    md_block = (
        f"#### Lampiran Gambar: {title_lbl}\n\n"
        f"![{title_lbl}]({public_url})\n\n"
        f"*Keterangan:* {ai_desc}"
    )

    entry = {
        "id": item_id,
        "kind": "image",
        "label": title_lbl,
        "filename": file.filename,
        "url": public_url,
        "description": ai_desc,
        "markdown": md_block,
        "created_at": datetime.utcnow().isoformat(),
    }

    items = _get_inputs_list(project)
    items.append(entry)
    _save_inputs_list(project, items, db)
    return entry


class DiagramRequest(BaseModel):
    diagram_type: str = "kerangka_berpikir"  # kerangka_berpikir | alur_penelitian
    title: Optional[str] = None
    nodes: List[str] = []
    target_var: Optional[str] = "Variabel Dependen (Y)"


@router.post("/diagram")
def create_academic_diagram(project_id: int, payload: DiagramRequest, db: Session = Depends(get_db)):
    project = _get_project_or_404(project_id, db)
    proj_dir = os.path.join(ASSETS_ROOT, str(project_id))
    os.makedirs(proj_dir, exist_ok=True)
    item_id = uuid.uuid4().hex[:10]

    diag = generate_academic_diagram(
        diagram_type=payload.diagram_type,
        title=payload.title or "",
        nodes=payload.nodes,
        output_dir=proj_dir,
        project_id=project_id,
        item_id=item_id,
        target_var=payload.target_var or "Variabel Dependen (Y)",
    )

    entry = {
        "id": item_id,
        "kind": "diagram",
        "diagram_type": diag["diagram_type"],
        "label": diag["title"],
        "url": diag["url"],
        "markdown": f"#### {diag['title']}\n\n{diag['markdown']}",
        "created_at": datetime.utcnow().isoformat(),
    }
    items = _get_inputs_list(project)
    items.append(entry)
    _save_inputs_list(project, items, db)
    return entry


@router.delete("/{item_id}")
def delete_research_input(project_id: int, item_id: str, db: Session = Depends(get_db)):
    project = _get_project_or_404(project_id, db)
    items = _get_inputs_list(project)
    kept = [it for it in items if it.get("id") != item_id]
    if len(kept) == len(items):
        raise HTTPException(status_code=404, detail="Item tidak ditemukan.")
    _save_inputs_list(project, kept, db)
    return {"ok": True, "deleted_id": item_id}
