import asyncio
import time
from typing import Any, Dict, List, Optional
import httpx
from fastapi import APIRouter, Body
from pydantic import BaseModel
from backend.app.llm.client import LLMClient
from backend.app.llm.local_settings import (
    get_public_settings,
    load_local_settings,
    requires_api_key,
    save_local_settings,
)
from backend.app.writing.ai_detector import audit_ai_content

router = APIRouter(tags=["local-settings"])


class LocalApiTestRequest(BaseModel):
    provider_preset: Optional[str] = None
    llm_base_url: Optional[str] = None
    llm_api_key: Optional[str] = None
    llm_model: Optional[str] = None
    humanize_model: Optional[str] = None
    judge_model: Optional[str] = None
    search_model: Optional[str] = None


class AiDetectRequest(BaseModel):
    text: str


def _friendly_http_error(status_code: int, body_text: str) -> str:
    preview = (body_text or "").strip().replace("\n", " ")[:180]
    if status_code in (401, 403):
        return f"HTTP {status_code}: API Key tidak valid atau akses ditolak ({preview})"
    if status_code == 404:
        return f"HTTP 404: Nama model atau endpoint /chat/completions tidak ditemukan ({preview})"
    if status_code == 429:
        return f"HTTP 429: Rate limit tercapai atau kuota/saldo API habis ({preview})"
    return f"HTTP {status_code}: {preview or 'Kesalahan tidak diketahui'}"


async def _probe_single_model(
    client: httpx.AsyncClient,
    url: str,
    headers: Dict[str, str],
    role: str,
    model_name: str,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    try:
        res = await client.post(
            url,
            headers=headers,
            json={
                "model": model_name,
                "messages": [{"role": "user", "content": "Balas singkat hanya dengan kata: OK"}],
                "max_tokens": 20,
                "temperature": 0.0,
                "stream": False,
            },
        )
        latency_ms = int((time.perf_counter() - t0) * 1000)
        if res.status_code != 200:
            return {
                "role": role,
                "model": model_name,
                "ok": False,
                "latency_ms": latency_ms,
                "reply_preview": "",
                "error": _friendly_http_error(res.status_code, res.text),
            }
        raw_reply = LLMClient._parse_sse_or_json(res)
        reply = LLMClient._clean_output(raw_reply)
        return {
            "role": role,
            "model": model_name,
            "ok": True,
            "latency_ms": latency_ms,
            "reply_preview": (reply[:120] or "OK"),
            "error": "",
        }
    except httpx.ConnectError:
        return {
            "role": role,
            "model": model_name,
            "ok": False,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "reply_preview": "",
            "error": f"Tidak dapat terhubung ke {url}. Pastikan Base URL benar atau server lokal aktif.",
        }
    except httpx.ReadTimeout:
        return {
            "role": role,
            "model": model_name,
            "ok": False,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "reply_preview": "",
            "error": "Timeout: model terlalu lama merespons (>30 detik).",
        }
    except Exception as exc:
        return {
            "role": role,
            "model": model_name,
            "ok": False,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "reply_preview": "",
            "error": f"{type(exc).__name__}: {exc}",
        }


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
    write_model = ((payload.llm_model if payload else None) or saved.get("llm_model") or "").strip()

    if not base_url:
        return {
            "ok": False,
            "base_url": base_url,
            "model": write_model,
            "latency_ms": 0,
            "reply_preview": "",
            "error": "Base URL wajib diisi.",
            "results": [],
        }
    if not write_model:
        return {
            "ok": False,
            "base_url": base_url,
            "model": write_model,
            "latency_ms": 0,
            "reply_preview": "",
            "error": "Model Penulis (Write) wajib diisi.",
            "results": [],
        }
    preset = ((payload.provider_preset if payload else None) or saved.get("provider_preset") or "").strip()
    if not api_key and requires_api_key(base_url, preset):
        err_msg = (
            "API Key 9Router wajib diisi (salin dari dashboard 9Router Anda)."
            if preset == "ninerouter_local" or ":20128" in base_url
            else "API Key wajib diisi untuk endpoint ini."
        )
        return {
            "ok": False,
            "base_url": base_url,
            "model": write_model,
            "latency_ms": 0,
            "reply_preview": "",
            "error": err_msg,
            "results": [],
        }

    # Kumpulkan model utama + model peran khusus yang berbeda agar semuanya tervalidasi
    roles_to_test: List[tuple[str, str]] = [("Write", write_model)]
    seen_models = {write_model}
    if payload is not None:
        extra_roles = [
            ("Humanize", (payload.humanize_model or "").strip()),
            ("Judge", (payload.judge_model or "").strip()),
            ("Search", (payload.search_model or "").strip()),
        ]
    else:
        extra_roles = [
            ("Humanize", (saved.get("humanize_model") or "").strip()),
            ("Judge", (saved.get("judge_model") or "").strip()),
            ("Search", (saved.get("search_model") or "").strip()),
        ]
    for role_name, mod_name in extra_roles:
        if mod_name and mod_name not in seen_models:
            seen_models.add(mod_name)
            roles_to_test.append((role_name, mod_name))

    url = f"{base_url}/chat/completions"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    async with httpx.AsyncClient(timeout=httpx.Timeout(connect=12.0, read=30.0, write=15.0, pool=10.0)) as client:
        results = await asyncio.gather(
            *[_probe_single_model(client, url, headers, r_name, m_name) for r_name, m_name in roles_to_test]
        )

    all_ok = all(r["ok"] for r in results)
    primary = results[0]
    failed = [f"{r['role']} ({r['model']}): {r['error']}" for r in results if not r["ok"]]
    return {
        "ok": all_ok,
        "base_url": base_url,
        "model": primary["model"],
        "latency_ms": primary["latency_ms"],
        "reply_preview": primary["reply_preview"],
        "error": " | ".join(failed) if failed else "",
        "results": results,
    }


@router.post("/api/tools/ai-detect")
def detect_ai_score_local(payload: AiDetectRequest):
    text = (payload.text or "").strip()
    if not text:
        return {"ai_score": 0, "label": "Kosong", "details": {}}
    return audit_ai_content(text)
