async def _smart_fetch_pdf_bytes(candidates: list[str], doi: str = "") -> bytes:
    """Ambil bytes PDF dari URL langsung, halaman viewer OJS (iframe/link), atau API OpenAlex via DOI."""
    import re, httpx
    from backend.app.auth.security import validate_safe_public_url
    from backend.app.config import settings

    hdrs = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0 Safari/537.36"}
    urls = [u.strip() for u in candidates if u and str(u).strip()]

    def _safe_url_or_none(raw_u: str) -> str | None:
        try:
            return validate_safe_public_url(raw_u)
        except Exception:
            return None

    clean_doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", (doi or ""), flags=re.I).strip()
    if clean_doi:
        try:
            async with httpx.AsyncClient(timeout=8.0, headers=hdrs) as c:
                r_oa = await c.get(f"https://api.openalex.org/works/https://doi.org/{clean_doi}")
                if r_oa.status_code == 200:
                    oa_data = r_oa.json()
                    pdf_u = (oa_data.get("best_oa_location") or {}).get("pdf_url") or (oa_data.get("open_access") or {}).get("oa_url")
                    if pdf_u and pdf_u not in urls:
                        urls.append(pdf_u)
        except Exception:
            pass

    try:
        from curl_cffi import requests as cffi_req
        for u in urls:
            safe_u = _safe_url_or_none(u)
            if not safe_u:
                continue
            try:
                r_cf = cffi_req.get(safe_u, impersonate="chrome", timeout=20, allow_redirects=True)
                if r_cf.status_code != 200:
                    continue
                if r_cf.content[:4] == b"%PDF":
                    return r_cf.content
                html_cf = r_cf.text or ""
                m_sub_cf = re.search(r"""(?:src|href)=["']([^"']*(?:/article/download/|/galley/|\.pdf)[^"']*)["']""", html_cf, flags=re.I)
                if m_sub_cf:
                    sub_url_cf = _safe_url_or_none(httpx.URL(safe_u).join(m_sub_cf.group(1)).__str__())
                    if not sub_url_cf:
                        continue
                    r_cf2 = cffi_req.get(sub_url_cf, impersonate="chrome", timeout=20, allow_redirects=True)
                    if r_cf2.status_code == 200 and r_cf2.content[:4] == b"%PDF":
                        return r_cf2.content
            except Exception:
                continue
    except Exception:
        pass

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, verify=False, headers=hdrs) as client:
        for u in urls:
            safe_u = _safe_url_or_none(u)
            if not safe_u:
                continue
            try:
                resp = await client.get(safe_u)
                if resp.status_code != 200:
                    continue
                if resp.content[:4] == b"%PDF":
                    return resp.content
                html = resp.text or ""
                m_sub = re.search(r"""(?:src|href)=["']([^"']*(?:/article/download/|/galley/|\.pdf)[^"']*)["']""", html, flags=re.I)
                if m_sub:
                    sub_url = _safe_url_or_none(httpx.URL(safe_u).join(m_sub.group(1)).__str__())
                    if not sub_url:
                        continue
                    resp2 = await client.get(sub_url)
                    if resp2.status_code == 200 and resp2.content[:4] == b"%PDF":
                        return resp2.content
            except Exception:
                continue
    if not getattr(settings, "enable_browser_adapters", True):
        return b""
    # Cadangan terakhir: gunakan CloakBrowser (profil persisten UIN SATU) atau Playwright async
    def _fetch_pdf_via_cloak_sync(target_urls: list[str]) -> bytes:
        import os, re
        from dotenv import load_dotenv
        load_dotenv(".env")
        headless_mode = bool(getattr(settings, "browser_headless", False))
        profile_dir = os.path.join("data", "pw_uinsatu_profile")
        os.makedirs(profile_dir, exist_ok=True)
        launch_args = ["--no-first-run", "--no-default-browser-check", "--window-position=100,100", "--window-size=1280,800"]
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
                    accept_downloads=True,
                    license_key=key or None,
                    args=launch_args,
                )
            elif hasattr(cloakbrowser, "launch"):
                browser_obj = cloakbrowser.launch(headless=headless_mode, humanize=True, license_key=key or None, args=launch_args)
                ctx = browser_obj.new_context(locale="id-ID", accept_downloads=True)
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
                    accept_downloads=True,
                    args=launch_args + ["--disable-blink-features=AutomationControlled"],
                    ignore_default_args=["--enable-automation"],
                )
            except Exception:
                if pw_driver:
                    pw_driver.stop()
                return b""

        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for u in target_urls:
                try:
                    m_eprint = re.match(r"^(https?://repo\.uinsatu\.ac\.id/\d+)/", u, re.I)
                    base_u = (m_eprint.group(1) + "/") if m_eprint else u.replace("/article/download/", "/article/view/")
                    page.goto(base_u, wait_until="domcontentloaded", timeout=30000)
                    for _ in range(25):
                        t_now = page.title() or ""
                        h_now = page.content()
                        if "Just a moment" not in t_now and "Attention Required" not in t_now and len(h_now) > 1500:
                            break
                        page.wait_for_timeout(1000)

                    api_resp = ctx.request.get(u, headers={"Referer": base_u}, timeout=30000)
                    if api_resp.status == 200:
                        body = api_resp.body()
                        if body[:4] == b"%PDF":
                            return body

                    try:
                        with page.expect_download(timeout=15000) as dl_info:
                            page.evaluate("(target) => { window.location.href = target; }", u)
                        dl = dl_info.value
                        dl_path = dl.path()
                        if dl_path:
                            with open(dl_path, "rb") as f_pdf:
                                body = f_pdf.read()
                            if body[:4] == b"%PDF":
                                return body
                    except Exception:
                        pass
                except Exception:
                    continue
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
        return b""

    try:
        import asyncio
        loop = asyncio.get_running_loop()
        pdf_bytes = await loop.run_in_executor(None, _fetch_pdf_via_cloak_sync, urls)
        if pdf_bytes and pdf_bytes[:4] == b"%PDF":
            return pdf_bytes
    except Exception:
        pass

    return b""

import re
import json
import asyncio
import tempfile
import httpx
from fastapi import APIRouter, Depends, BackgroundTasks
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from backend.app.db import get_db, SessionLocal
from backend.app.models import ProjectSource, Source
from backend.app.citations.turabian import TurabianFormatter
from backend.app.routers.sources_ingest import _auto_push_to_zotero, _extract_pdf_page_map

from backend.app.auth.supabase_auth import require_project_access

router = APIRouter(prefix="/api/projects/{project_id}/sources", tags=["project-sources"], dependencies=[Depends(require_project_access)])


async def _enrich_and_sync_source_bg(source_id: int):
    """Lengkapi DOI resmi, indeks halaman PDF (jika ada oa_url), dan sinkronkan otomatis ke Zotero."""
    db = SessionLocal()
    try:
        src = db.query(Source).filter(Source.id == source_id).first()
        if not src:
            return

        changed = False
        raw_title = (src.title or "").strip()
        if (src.type or "").lower() == "book" and src.oa_url:
            src.oa_url = None
            changed = True
        is_statute = TurabianFormatter._is_statute_source({"type": src.type, "origin_db": src.origin_db}, raw_title)

        # 1. Resolve DOI & rentang pages resmi dari CrossRef bila belum ada (khusus non-UU)
        if not is_statute and (not src.doi or not src.pages):
            try:
                async with httpx.AsyncClient(timeout=6.0) as client:
                    r = await client.get(
                        "https://api.crossref.org/works",
                        params={"query.title": raw_title, "rows": 2, "select": "DOI,title,page"},
                    )
                    if r.status_code == 200:
                        q_w = set(re.findall(r"[a-z0-9]{4,}", raw_title.lower()))
                        for it in r.json().get("message", {}).get("items", []):
                            it_t = (it.get("title") or [""])[0].lower()
                            c_w = set(re.findall(r"[a-z0-9]{4,}", it_t))
                            if q_w and len(q_w & c_w) / max(1, len(q_w)) >= 0.65:
                                cr_doi = (it.get("DOI") or "").strip()
                                cr_page = (it.get("page") or "").strip()
                                if cr_doi and not src.doi:
                                    src.doi = cr_doi
                                    changed = True
                                if cr_page and not src.pages:
                                    src.pages = cr_page
                                    changed = True
                                break
            except Exception:
                pass

        # 0. Cek apakah sumber identik (DOI / URL / Judul sama) sudah pernah diindeks & masuk Zotero di proyek lain
        norm_title = re.sub(r"[^a-z0-9]+", "", (src.title or "").lower())
        existing_sources = db.query(Source).filter(Source.id != src.id).all()
        for ex in existing_sources:
            same_doi = bool(src.doi and ex.doi and src.doi.strip().lower() == ex.doi.strip().lower())
            same_url = bool(src.url and ex.url and src.url.strip().lower() == ex.url.strip().lower())
            ex_norm = re.sub(r"[^a-z0-9]+", "", (ex.title or "").lower())
            same_title = bool(len(norm_title) > 15 and norm_title == ex_norm)
            if same_doi or same_url or same_title:
                ex_raw = ex.raw if isinstance(ex.raw, dict) else {}
                if ex_raw.get("page_texts") and not (src.raw or {}).get("page_texts"):
                    r_copy = dict(src.raw) if isinstance(src.raw, dict) else {}
                    r_copy["page_texts"] = ex_raw["page_texts"]
                    if ex_raw.get("ai_page_quotes"):
                        r_copy["ai_page_quotes"] = ex_raw["ai_page_quotes"]
                        r_copy["ai_reader_engine"] = ex_raw.get("ai_reader_engine", "cached")
                    if ex_raw.get("zotero"):
                        r_copy["zotero"] = ex_raw["zotero"]
                    src.raw = r_copy
                    if ex.abstract and not src.abstract:
                        src.abstract = ex.abstract
                    if ex.pages and not src.pages:
                        src.pages = ex.pages
                    changed = True
                if (ex_raw.get("zotero") or {}).get("zotero_item_key") or (ex_raw.get("zotero") or {}).get("source_mode") == "zotero_managed":
                    if changed:
                        db.commit()
                    return
                break

        # 2. Indeks teks per halaman otomatis ke raw['page_texts'] jika ada oa_url/url PDF
        raw_dict = dict(src.raw) if isinstance(src.raw, dict) else {}
        is_uinsatu_book = (src.type or "").lower() == "book" and (src.origin_db or "").lower() == "repo_uinsatu"
        if not raw_dict.get("page_texts") and not is_uinsatu_book:
            cands = [str(c).strip() for c in (src.oa_url, src.url) if c and str(c).strip()]
            if cands or src.doi:
                m_start = re.search(r"(\d+)", str(src.pages or "1"))
                start_pg = int(m_start.group(1)) if m_start else 1
                try:
                    pdf_bytes = await _smart_fetch_pdf_bytes(cands, doi=src.doi or "")
                    if pdf_bytes and len(pdf_bytes) > 1000:
                        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                            tmp.write(pdf_bytes)
                            tmp_path = tmp.name
                        pmap = await asyncio.to_thread(_extract_pdf_page_map, tmp_path, start_pg)
                        if pmap:
                            raw_dict["page_texts"] = pmap
                            src.raw = raw_dict
                            # Sisipkan ringkasan berlabel halaman agar LLM langsung membaca nomor halaman aktual
                            labeled_snippets = [f"[Halaman {k}] {v[:650]}" for k, v in list(pmap.items())[:8]]
                            src.abstract = "\n".join(labeled_snippets)[:6000]
                            changed = True
                except Exception:
                    pass

        # 2b. Ekstrak kartu kutipan & nomor halaman asli via 9Router di worker thread (non-blocking)
        pmap_now = (src.raw or {}).get("page_texts") if isinstance(src.raw, dict) else None
        if isinstance(pmap_now, dict) and pmap_now and not (src.raw or {}).get("ai_page_quotes"):
            try:
                from backend.app.citations.ai_page_reader import extract_page_quotes_with_ai
                q_list, eng_used = await asyncio.to_thread(extract_page_quotes_with_ai, src.title or "", pmap_now)
                if q_list:
                    r_upd = dict(src.raw) if isinstance(src.raw, dict) else {}
                    r_upd["ai_page_quotes"] = q_list
                    r_upd["ai_reader_engine"] = eng_used
                    z_rec = dict(r_upd.get("zotero") or {})
                    z_rec["source_mode"] = "zotero_managed"
                    z_rec["ai_verified_quotes"] = q_list
                    r_upd["zotero"] = z_rec
                    src.raw = r_upd
                    changed = True
            except Exception:
                pass

        if changed:
            db.commit()
            db.refresh(src)

        # 3. Otomatis sinkronkan ke Zotero
        await _auto_push_to_zotero(src)
    finally:
        db.close()


# ==============================================================================
# Ekspor Daftar Sumber Terpilih ke Format .RIS (Zotero/Mendeley) & .BIB (BibTeX)
# ==============================================================================
@router.get("/export/{fmt}")
def export_selected_sources_bib_ris(
    project_id: int,
    fmt: str,
    db: Session = Depends(get_db),
):
    import re as _ref_re
    from fastapi import HTTPException as _RefHTTPException
    from fastapi.responses import Response as _RefResponse
    from backend.app.models import Source as _RefSource, ProjectSource as _RefPS, Project as _RefProj

    fmt_clean = (fmt or "").strip().lower()
    if fmt_clean not in ("ris", "bib"):
        raise _RefHTTPException(status_code=400, detail="Format ekspor referensi harus 'ris' atau 'bib'.")

    proj = db.query(_RefProj).filter(_RefProj.id == project_id).first()
    if not proj:
        raise _RefHTTPException(status_code=404, detail="Proyek tidak ditemukan")

    sources = (
        db.query(_RefSource)
        .join(_RefPS, _RefPS.source_id == _RefSource.id)
        .filter(_RefPS.project_id == project_id, _RefPS.state == "selected")
        .all()
    )
    if not sources:
        raise _RefHTTPException(status_code=400, detail="Belum ada sumber terpilih pada proyek ini.")

    def _iter_authors(src_obj):
        res = []
        for a in (src_obj.authors or []):
            if isinstance(a, dict):
                fam = (a.get("family") or "").strip()
                giv = (a.get("given") or "").strip()
                if fam and giv:
                    res.append((fam, giv))
                elif fam or giv:
                    res.append((fam or giv, ""))
            elif str(a).strip():
                tokens = str(a).strip().split()
                if len(tokens) > 1:
                    res.append((tokens[-1], " ".join(tokens[:-1])))
                else:
                    res.append((tokens[0], ""))
        return res

    if fmt_clean == "ris":
        blocks = []
        ris_type_map = {
            "book": "BOOK",
            "statute": "STAT",
            "legislation": "STAT",
            "regulation": "STAT",
            "thesis": "THES",
            "conference-paper": "CONF",
        }
        for s in sources:
            ty = ris_type_map.get((s.type or "").lower(), "JOUR")
            lines = [f"TY  - {ty}"]
            if s.title:
                lines.append(f"TI  - {s.title.strip()}")
            for fam, giv in _iter_authors(s):
                lines.append(f"AU  - {fam}, {giv}" if giv else f"AU  - {fam}")
            if s.year:
                lines.append(f"PY  - {s.year}")
            if s.venue:
                lines.append(f"JO  - {s.venue.strip()}")
            if s.publisher:
                lines.append(f"PB  - {s.publisher.strip()}")
            if s.city:
                lines.append(f"CY  - {s.city.strip()}")
            if s.volume:
                lines.append(f"VL  - {s.volume.strip()}")
            if s.issue:
                lines.append(f"IS  - {s.issue.strip()}")
            if s.pages:
                pg = str(s.pages).strip()
                if "-" in pg:
                    sp, ep = pg.split("-", 1)
                    lines.append(f"SP  - {sp.strip()}")
                    lines.append(f"EP  - {ep.strip()}")
                else:
                    lines.append(f"SP  - {pg}")
            if s.doi:
                lines.append(f"DO  - {s.doi.strip()}")
            if s.url or s.oa_url:
                lines.append(f"UR  - {(s.url or s.oa_url).strip()}")
            lines.append("ER  - ")
            blocks.append("\n".join(lines))
        content = "\n\n".join(blocks) + "\n"
        return _RefResponse(
            content=content,
            media_type="application/x-research-info-systems; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="referensi_proyek_{project_id}.ris"'},
        )

    # Format BibTeX (.bib)
    bib_type_map = {
        "book": "book",
        "statute": "misc",
        "legislation": "misc",
        "regulation": "misc",
        "thesis": "phdthesis",
        "conference-paper": "inproceedings",
    }

    def _bib_esc(val: str) -> str:
        return str(val or "").replace("{", "\\{").replace("}", "\\}").strip()

    entries = []
    for s in sources:
        btype = bib_type_map.get((s.type or "").lower(), "article")
        auths = _iter_authors(s)
        first_key = _ref_re.sub(r"[^a-zA-Z0-9]", "", auths[0][0].lower()) if auths else "ref"
        cite_key = f"{first_key or 'ref'}{s.year or 'nd'}_{s.id}"
        fields = []
        if s.title:
            fields.append(f"  title = {{{_bib_esc(s.title)}}}")
        if auths:
            auth_str = " and ".join([f"{fam}, {giv}" if giv else fam for fam, giv in auths])
            fields.append(f"  author = {{{_bib_esc(auth_str)}}}")
        if s.year:
            fields.append(f"  year = {{{s.year}}}")
        if s.venue:
            fld_name = "booktitle" if btype == "inproceedings" else "journal"
            fields.append(f"  {fld_name} = {{{_bib_esc(s.venue)}}}")
        if s.publisher:
            fields.append(f"  publisher = {{{_bib_esc(s.publisher)}}}")
        if s.city:
            fields.append(f"  address = {{{_bib_esc(s.city)}}}")
        if s.volume:
            fields.append(f"  volume = {{{_bib_esc(s.volume)}}}")
        if s.issue:
            fields.append(f"  number = {{{_bib_esc(s.issue)}}}")
        if s.pages:
            fields.append(f"  pages = {{{_bib_esc(s.pages)}}}")
        if s.doi:
            fields.append(f"  doi = {{{_bib_esc(s.doi)}}}")
        if s.url or s.oa_url:
            fields.append(f"  url = {{{_bib_esc(s.url or s.oa_url)}}}")
        entries.append(f"@{btype}{{{cite_key},\n" + ",\n".join(fields) + "\n}")

    bib_content = "\n\n".join(entries) + "\n"
    return _RefResponse(
        content=bib_content,
        media_type="application/x-bibtex; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="referensi_proyek_{project_id}.bib"'},
    )


@router.get("/selected")
def list_selected_sources(project_id: int, db: Session = Depends(get_db)):
    rows = (
        db.query(ProjectSource, Source)
        .join(Source, ProjectSource.source_id == Source.id)
        .filter(ProjectSource.project_id == project_id, ProjectSource.state == "selected")
        .all()
    )
    items = []
    for ps, s in rows:
        is_user = bool((s.flags or {}).get("user_provided")) or s.origin_db in ("user_upload", "user_manual")
        items.append({
            "id": s.id,
            "title": s.title,
            "authors": s.authors or [],
            "year": s.year,
            "type": s.type,
            "venue": s.venue,
            "publisher": s.publisher,
            "pages": s.pages,
            "url": s.url,
            "origin_db": s.origin_db,
            "user_provided": is_user,
            "role": ps.role,
        })
    return items


@router.post("/{source_id}/select")
def select_source(project_id: int, source_id: int, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    ps = db.query(ProjectSource).filter_by(project_id=project_id, source_id=source_id).first()
    if not ps:
        ps = ProjectSource(project_id=project_id, source_id=source_id, state="selected", role="teori", relevance_score=1.0)
        db.add(ps)
    else:
        ps.state = "selected"
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(ProjectSource).filter_by(project_id=project_id, source_id=source_id).first()
        if existing and existing.state != "selected":
            existing.state = "selected"
            db.commit()
    background_tasks.add_task(_enrich_and_sync_source_bg, source_id)
    return {"status": "success", "message": "Sumber berhasil dipilih, diindeks, dan disinkronkan ke Zotero."}


@router.delete("/{source_id}")
def unselect_source(project_id: int, source_id: int, db: Session = Depends(get_db)):
    ps = db.query(ProjectSource).filter_by(project_id=project_id, source_id=source_id).first()
    if ps:
        db.delete(ps)
        db.commit()
    return {"status": "success", "message": "Sumber dihapus dari daftar terpilih."}
