import time
from typing import Any, Dict, Optional
import httpx
from fastapi import APIRouter, Body
from pydantic import BaseModel
from backend.app.llm.local_settings import (
    get_public_settings,
    is_local_endpoint,
    load_local_settings,
    save_local_settings,
)
from backend.app.writing.ai_detector import audit_ai_content

router = APIRouter(tags=["local-settings"])


class LocalApiTestRequest(BaseModel):
    provider_preset: Optional[str] = None
    llm_base_url: Optional[str] = None
    llm_api_key: Optional[str] = None
    llm_model: Optional[str] = None


class AiDetectRequest(BaseModel):
    text: str


@router.get("/api/local-settings")
def read_local_settings():
    return get_public_settings()


@router.post("/api/local-settings")
def update_local_settings(payload: Dict[str, Any] = Body(...)):
    save_local_settings(payload)
    return get_public_settings()


@router.post("/api/local-settings/test")
async def test_local_settings_connection(payload: Optional[LocalApiTestRequest] = Body(default=None)):
    saved = load_local_settings()
    base_url = ((payload.llm_base_url if payload else None) or saved.get("llm_base_url") or "").strip().rstrip("/")
    api_key = ((payload.llm_api_key if payload else None) or saved.get("llm_api_key") or "").strip()
    model = ((payload.llm_model if payload else None) or saved.get("llm_model") or "").strip()

    if not base_url:
        return {"ok": False, "base_url": base_url, "model": model, "latency_ms": 0, "reply_preview": "", "error": "Base URL wajib diisi."}
    if not model:
        return {"ok": False, "base_url": base_url, "model": model, "latency_ms": 0, "reply_preview": "", "error": "Nama Model Penulis wajib diisi."}
    if not api_key and not is_local_endpoint(base_url):
        return {"ok": False, "base_url": base_url, "model": model, "latency_ms": 0, "reply_preview": "", "error": "API Key wajib diisi untuk endpoint cloud."}

    url = f"{base_url}/chat/completions"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=12.0, read=30.0, write=15.0, pool=10.0)) as client:
            res = await client.post(
                url,
                headers=headers,
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": "Balas singkat hanya dengan kata: OK"}],
                    "max_tokens": 20,
                    "temperature": 0.0,
                    "stream": False,
                },
            )
        latency_ms = int((time.perf_counter() - t0) * 1000)
        if res.status_code != 200:
            return {
                "ok": False,
                "base_url": base_url,
                "model": model,
                "latency_ms": latency_ms,
                "reply_preview": "",
                "error": f"HTTP {res.status_code}: {(res.text or '')[:220]}",
            }
        data = res.json()
        reply = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        return {
            "ok": True,
            "base_url": base_url,
            "model": model,
            "latency_ms": latency_ms,
            "reply_preview": reply[:120] or "OK",
            "error": "",
        }
    except Exception as exc:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": False,
            "base_url": base_url,
            "model": model,
            "latency_ms": latency_ms,
            "reply_preview": "",
            "error": f"{type(exc).__name__}: {exc}",
        }


@router.post("/api/tools/ai-detect")
def detect_ai_score_local(payload: AiDetectRequest):
    text = (payload.text or "").strip()
    if not text:
        return {"ai_score": 0, "label": "Kosong", "details": {}}
    return audit_ai_content(text)
