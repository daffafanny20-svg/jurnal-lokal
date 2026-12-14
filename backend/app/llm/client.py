import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional
import httpx
from backend.app.llm.local_settings import is_api_configured, is_local_endpoint, load_local_settings

ACTIVE_AI_ENGINE: ContextVar[str] = ContextVar("ACTIVE_AI_ENGINE", default="standard")
ACTIVE_PARAPHRASE_COMBO: ContextVar[str] = ContextVar("ACTIVE_PARAPHRASE_COMBO", default="")

PRIORITY_FALLBACK_MODELS: list[str] = []
PRIORITY_JUDGE_MODELS: list[str] = []
PRIORITY_HUMANIZE_MODELS: list[str] = []
PARAPHRASE_COMBOS: dict[str, dict] = {}


@contextmanager
def use_ai_engine(engine: Optional[str], paraphrase_combo: Optional[str] = None):
    norm = (engine or "standard").strip().lower()
    if norm == "premium":
        norm = "ultra_premium"
    if norm not in ("standard", "ultra_premium", "deep_analysis"):
        norm = "standard"
    combo_norm = (paraphrase_combo or "").strip().lower()
    tok_e = ACTIVE_AI_ENGINE.set(norm)
    tok_c = ACTIVE_PARAPHRASE_COMBO.set(combo_norm)
    try:
        yield norm
    finally:
        ACTIVE_PARAPHRASE_COMBO.reset(tok_c)
        ACTIVE_AI_ENGINE.reset(tok_e)


def is_weize_configured() -> bool:
    return is_api_configured()


def can_user_use_ultra_premium(user) -> bool:
    return True


def can_user_use_pro_or_above(user) -> bool:
    return True


def resolve_allowed_ai_engine(requested: Optional[str], user, db=None) -> str:
    req = (requested or "standard").strip().lower()
    if req == "premium":
        return "ultra_premium"
    if req in ("standard", "ultra_premium", "deep_analysis"):
        return req
    return "standard"


def resolve_allowed_paraphrase_combo(
    requested_combo: Optional[str],
    requested_engine: Optional[str],
    user,
    db=None,
) -> tuple[str, Optional[str]]:
    return resolve_allowed_ai_engine(requested_engine, user, db), None


class LLMClient:
    def __init__(self, purpose: str = "writing", ai_engine: Optional[str] = None):
        self.purpose = (purpose or "writing").lower().strip()
        self.ai_engine = ai_engine
        init_queue = self._resolve_model_queue(load_local_settings(), self.purpose)
        self.model: str = init_queue[0] if init_queue else ""

    @staticmethod
    def _clean_output(text: str) -> str:
        if not text:
            return ""
        cleaned = re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE).strip()
        return cleaned

    @staticmethod
    def _looks_like_code_hallucination(text: str) -> bool:
        low = (text or "").lower()
        return "```php" in low or "```python" in low or "```javascript" in low

    def _resolve_model_queue(self, cfg: dict, p_check: str) -> list[str]:
        base_model = (cfg.get("llm_model") or "").strip()
        if p_check in ("judge", "assignment_judge"):
            primary = (cfg.get("judge_model") or base_model).strip()
        elif p_check in ("humanize", "humanize_deep", "assignment_humanize"):
            primary = (cfg.get("humanize_model") or base_model).strip()
        elif p_check == "search":
            primary = (cfg.get("search_model") or base_model).strip()
        elif p_check == "format":
            primary = (cfg.get("format_model") or base_model).strip()
        else:
            primary = base_model

        raw_fb = [m.strip() for m in (cfg.get("fallback_models") or "").split(",") if m.strip()]
        queue: list[str] = []
        for m in [primary, base_model, *raw_fb]:
            if m and m not in queue:
                queue.append(m)
        return queue

    @staticmethod
    def _parse_sse_or_json(res: httpx.Response) -> str:
        ctype = (res.headers.get("content-type") or "").lower()
        text_body = res.text or ""
        if "text/event-stream" in ctype or text_body.lstrip().startswith("data:"):
            parts: list[str] = []
            for line in text_body.splitlines():
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]" or not payload:
                    continue
                try:
                    chunk = json.loads(payload)
                    delta = ((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content")
                    if delta:
                        parts.append(delta)
                except Exception:
                    continue
            return "".join(parts)

        data = res.json()
        msg_obj = (data.get("choices") or [{}])[0].get("message") or {}
        return msg_obj.get("content") or ""

    async def generate_completion(self, system_prompt: str, user_prompt: str) -> str:
        cfg = load_local_settings()
        if not is_api_configured(cfg):
            return (
                "[API BELUM DIATUR: Klik tombol 'Pengaturan API' di pojok kanan atas "
                "untuk memasukkan Base URL, API Key, dan nama Model Anda.]"
            )

        base_url = (cfg.get("llm_base_url") or "").strip().rstrip("/")
        api_key = (cfg.get("llm_api_key") or "").strip()
        p_check = (self.purpose or "writing").strip().lower()
        model_queue = self._resolve_model_queue(cfg, p_check)
        self.model = model_queue[0] if model_queue else ""
        read_timeout = float(cfg.get("llm_timeout_seconds") or 240)
        if p_check == "search":
            read_timeout = min(read_timeout, 45.0)

        strict_system = (system_prompt or "").strip()
        if p_check not in ("search", "judge"):
            strict_system += (
                "\n\nLARANGAN KERAS: Tulis HANYA prosa naskah akademik berbahasa Indonesia. "
                "DILARANG menulis blok kode pemrograman."
            )

        engine_mode = (self.ai_engine or ACTIVE_AI_ENGINE.get() or "standard").strip().lower()
        if engine_mode == "deep_analysis":
            strict_system += (
                "\n\nMODE ANALISIS MENDALAM: Sajikan analisis ilmiah yang komprehensif, kritis, "
                "dan sistematis dengan sintesis literatur yang kuat."
            )

        url = f"{base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        elif not is_local_endpoint(base_url):
            return "[API KEY KOSONG: Lengkapi API Key Anda pada menu 'Pengaturan API'.]"

        errors_log: list[str] = []
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(connect=15.0, read=read_timeout, write=30.0, pool=15.0)
        ) as client:
            for model_id in model_queue:
                try:
                    res = await client.post(
                        url,
                        headers=headers,
                        json={
                            "model": model_id,
                            "messages": [
                                {"role": "system", "content": strict_system},
                                {"role": "user", "content": user_prompt},
                            ],
                            "temperature": 0.35 if p_check in ("judge", "search", "format") else 0.72,
                            "stream": False,
                        },
                    )
                    if res.status_code != 200:
                        preview = (res.text or "")[:180].replace("\n", " ")
                        errors_log.append(f"{model_id}: HTTP {res.status_code} ({preview})")
                        continue

                    raw_content = self._parse_sse_or_json(res)
                    cleaned = self._clean_output(raw_content)
                    if not cleaned:
                        errors_log.append(f"{model_id}: Respons kosong")
                        continue
                    if p_check != "search" and self._looks_like_code_hallucination(cleaned):
                        errors_log.append(f"{model_id}: Output berupa kode")
                        continue
                    self.model = model_id
                    return cleaned
                except httpx.ConnectError:
                    errors_log.append(f"{model_id}: Gagal terhubung ke {url}")
                except httpx.ReadTimeout:
                    errors_log.append(f"{model_id}: Timeout ({int(read_timeout)} detik)")
                except Exception as exc:
                    errors_log.append(f"{model_id}: {type(exc).__name__} - {exc}")

        return "[KESALAHAN LLM: " + " | ".join(errors_log) + "]"
