import html
import time
from typing import Dict, Optional
import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from backend.app.citations.zotero_web import (
    ZoteroWebClient,
    is_zotero_oauth_configured,
    zotero_oauth_exchange_access_token,
    zotero_oauth_request_token,
)
from backend.app.config import settings
from backend.app.llm.local_settings import get_public_settings, load_local_settings, save_local_settings

router = APIRouter(prefix="/api/zotero", tags=["zotero-local"])

QUICK_KEY_URL = (
    "https://www.zotero.org/settings/keys/new"
    "?name=JurnalKu+Lokal&library_access=1&write_access=1"
)

_ZOTERO_OAUTH_PENDING: Dict[str, tuple[str, float]] = {}
_ZOTERO_OAUTH_TTL_SEC = 600.0


def _prune_oauth_pending() -> None:
    now = time.time()
    for k in [k for k, (_, ts) in _ZOTERO_OAUTH_PENDING.items() if (now - ts) > _ZOTERO_OAUTH_TTL_SEC]:
        _ZOTERO_OAUTH_PENDING.pop(k, None)


class ZoteroConnectKeyRequest(BaseModel):
    api_key: str
    collection_key: Optional[str] = ""


@router.get("/status")
def get_zotero_local_status():
    pub = get_public_settings()
    cfg = load_local_settings()
    return {
        "connected": bool(pub.get("zotero_connected")),
        "user_id": pub.get("zotero_user_id") or "",
        "username": pub.get("zotero_username") or "",
        "collection_key": cfg.get("zotero_collection_key") or "",
        "api_key_masked": pub.get("zotero_api_key_masked") or "",
        "oauth_enabled": bool(pub.get("zotero_oauth_enabled")),
        "quick_key_url": QUICK_KEY_URL,
    }


@router.post("/connect-key")
async def connect_zotero_by_key(payload: ZoteroConnectKeyRequest):
    raw_key = (payload.api_key or "").strip()
    if not raw_key:
        raise HTTPException(status_code=400, detail="Zotero API Key wajib diisi.")

    url = f"https://api.zotero.org/keys/{raw_key}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.get(url, headers={"Zotero-API-Version": "3"})
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gagal menghubungi server Zotero: {type(exc).__name__}")

    if res.status_code != 200:
        raise HTTPException(status_code=400, detail="Zotero API Key tidak valid atau sudah dicabut.")

    info = res.json()
    z_uid = str(info.get("userID") or "").strip()
    z_username = str(info.get("username") or "").strip()
    write_access = bool(((info.get("access") or {}).get("user") or {}).get("write", False))
    if not z_uid:
        raise HTTPException(status_code=400, detail="User ID Zotero tidak ditemukan dari API Key tersebut.")
    if not write_access:
        raise HTTPException(
            status_code=400,
            detail="API Key ini belum memiliki izin tulis (Write Access). Centang 'Allow write access' saat membuat key di Zotero Web.",
        )

    save_local_settings({
        "zotero_user_id": z_uid,
        "zotero_api_key": raw_key,
        "zotero_username": z_username,
        "zotero_collection_key": (payload.collection_key or "").strip(),
    })
    pub = get_public_settings()
    return {
        "ok": True,
        "connected": True,
        "user_id": z_uid,
        "username": z_username,
        "write_access": write_access,
        "api_key_masked": pub.get("zotero_api_key_masked") or "",
    }


@router.post("/disconnect")
def disconnect_zotero():
    save_local_settings({
        "zotero_user_id": "",
        "clear_zotero_api_key": True,
        "zotero_username": "",
        "zotero_collection_key": "",
    })
    return {"ok": True, "connected": False}


@router.post("/oauth/start")
async def start_zotero_oauth(request: Request):
    if not is_zotero_oauth_configured():
        raise HTTPException(
            status_code=400,
            detail="OAuth Zotero belum dikonfigurasi (ZOTERO_OAUTH_CLIENT_KEY & SECRET kosong di .env). Gunakan tombol Buat Key Otomatis 1-Klik.",
        )
    callback_url = (getattr(settings, "zotero_oauth_callback_url", "") or "").strip()
    if not callback_url:
        host = request.headers.get("host") or "127.0.0.1:8081"
        proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
        callback_url = f"{proto}://{host}/api/zotero/oauth/callback"

    try:
        req_data = await zotero_oauth_request_token(callback_url=callback_url, app_name="JurnalKu Lokal")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gagal memulai login OAuth Zotero: {exc}")

    _prune_oauth_pending()
    _ZOTERO_OAUTH_PENDING[req_data["oauth_token"]] = (req_data["oauth_token_secret"], time.time())
    return {"authorize_url": req_data["authorize_url"]}


@router.get("/oauth/callback", response_class=HTMLResponse)
async def zotero_oauth_callback(oauth_token: str = "", oauth_verifier: str = ""):
    _prune_oauth_pending()
    entry = _ZOTERO_OAUTH_PENDING.pop((oauth_token or "").strip(), None)
    if not entry or not (oauth_verifier or "").strip():
        return HTMLResponse(
            "<html><body style='font-family:sans-serif;padding:24px;'>"
            "<h3>Sesi OAuth Zotero tidak valid atau kedaluwarsa.</h3>"
            "<p>Silakan tutup jendela ini dan ulangi dari tombol Zotero.</p></body></html>",
            status_code=400,
        )

    req_secret, _ = entry
    try:
        tok = await zotero_oauth_exchange_access_token(oauth_token, req_secret, oauth_verifier)
        save_local_settings({
            "zotero_user_id": tok["zotero_user_id"],
            "zotero_api_key": tok["api_key"],
            "zotero_username": tok.get("zotero_username") or "",
        })
        uname = html.escape(tok.get("zotero_username") or tok["zotero_user_id"])
        return HTMLResponse(
            f"""<!DOCTYPE html><html><body style="font-family:sans-serif;padding:28px;text-align:center;">
            <h3 style="color:#059669;">Zotero Terhubung (@{uname})!</h3>
            <p>Jendela ini akan tertutup otomatis...</p>
            <script>
                try {{
                    if (window.opener) {{
                        window.opener.postMessage({{ type: 'zotero-connected', username: {uname!r} }}, '*');
                    }}
                }} catch (e) {{}}
                setTimeout(function() {{ window.close(); }}, 800);
            </script>
            </body></html>"""
        )
    except Exception as exc:
        err = html.escape(str(exc))
        return HTMLResponse(
            f"<html><body style='font-family:sans-serif;padding:24px;'><h3>Gagal Menghubungkan Zotero</h3><p>{err}</p></body></html>",
            status_code=500,
        )
