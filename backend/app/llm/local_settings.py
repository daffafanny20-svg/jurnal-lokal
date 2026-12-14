import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional
from dotenv import dotenv_values
from backend.app.config import settings

ROOT_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[3]
ENV_PATH = ROOT_DIR / ".env"

PROVIDER_PRESETS: Dict[str, Dict[str, str]] = {
    "openai": {
        "label": "OpenAI Resmi",
        "base_url": "https://api.openai.com/v1",
        "example_model": "gpt-4o-mini",
        "needs_key": "1",
    },
    "openrouter": {
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "example_model": "google/gemini-2.5-flash",
        "needs_key": "1",
    },
    "gemini": {
        "label": "Google Gemini (OpenAI-Compatible)",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "example_model": "gemini-2.5-flash",
        "needs_key": "1",
    },
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "example_model": "llama-3.3-70b-versatile",
        "needs_key": "1",
    },
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "example_model": "deepseek-chat",
        "needs_key": "1",
    },
    "ninerouter_local": {
        "label": "9Router Lokal",
        "base_url": "http://localhost:20128/v1",
        "example_model": "skripsi-combo",
        "needs_key": "1",
    },
    "ollama_local": {
        "label": "Ollama Lokal",
        "base_url": "http://localhost:11434/v1",
        "example_model": "llama3.1:8b",
        "needs_key": "0",
    },
    "lmstudio_local": {
        "label": "LM Studio Lokal",
        "base_url": "http://localhost:1234/v1",
        "example_model": "local-model",
        "needs_key": "0",
    },
    "custom": {
        "label": "Custom OpenAI-Compatible",
        "base_url": "",
        "example_model": "",
        "needs_key": "1",
    },
}

_ENV_TO_CFG_MAP = {
    "LLM_PROVIDER_PRESET": "provider_preset",
    "LLM_BASE_URL": "llm_base_url",
    "LLM_API_KEY": "llm_api_key",
    "LLM_MODEL": "llm_model",
    "HUMANIZE_MODEL": "humanize_model",
    "JUDGE_MODEL": "judge_model",
    "FORMAT_MODEL": "format_model",
    "SEARCH_MODEL": "search_model",
    "WRITING_FALLBACK_MODELS": "fallback_models",
    "LLM_TIMEOUT_SECONDS": "llm_timeout_seconds",
    "OPENALEX_API_KEY": "openalex_api_key",
    "CORE_API_KEY": "core_api_key",
    "CONTACT_EMAIL": "contact_email",
    "ZOTERO_USER_ID": "zotero_user_id",
    "ZOTERO_API_KEY": "zotero_api_key",
    "ZOTERO_USERNAME": "zotero_username",
    "ZOTERO_COLLECTION_KEY": "zotero_collection_key",
    "ZOTERO_OAUTH_CLIENT_KEY": "zotero_oauth_client_key",
    "ZOTERO_OAUTH_CLIENT_SECRET": "zotero_oauth_client_secret",
    "ZOTERO_OAUTH_CALLBACK_URL": "zotero_oauth_callback_url",
}


def _default_config() -> Dict[str, Any]:
    return {
        "provider_preset": os.getenv("LLM_PROVIDER_PRESET", "openai").strip() or "openai",
        "llm_base_url": (settings.llm_base_url or "").strip(),
        "llm_api_key": (settings.llm_api_key or "").strip(),
        "llm_model": (settings.llm_model or "").strip(),
        "judge_model": os.getenv("JUDGE_MODEL", "").strip(),
        "humanize_model": os.getenv("HUMANIZE_MODEL", "").strip(),
        "format_model": (os.getenv("FORMAT_MODEL", "") or settings.weize_format_model or "").strip(),
        "search_model": os.getenv("SEARCH_MODEL", "").strip(),
        "fallback_models": os.getenv("WRITING_FALLBACK_MODELS", "").strip(),
        "llm_timeout_seconds": int(getattr(settings, "llm_timeout_seconds", 240) or 240),
        "openalex_api_key": (settings.openalex_api_key or "").strip(),
        "core_api_key": (settings.core_api_key or "").strip(),
        "contact_email": (settings.contact_email or "jurnal-lokal@localhost").strip(),
        "zotero_user_id": (settings.zotero_user_id or "").strip(),
        "zotero_api_key": (settings.zotero_api_key or "").strip(),
        "zotero_username": os.getenv("ZOTERO_USERNAME", "").strip(),
        "zotero_collection_key": (settings.zotero_collection_key or "").strip(),
        "zotero_oauth_client_key": (settings.zotero_oauth_client_key or "").strip(),
        "zotero_oauth_client_secret": (settings.zotero_oauth_client_secret or "").strip(),
        "zotero_oauth_callback_url": (settings.zotero_oauth_callback_url or "").strip(),
    }


def _format_env_value(val: Any) -> str:
    s = str(val if val is not None else "").replace("\r", " ").replace("\n", " ").strip()
    if any(ch in s for ch in (" ", "#", '"', "'")):
        escaped = s.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return s


def _write_env_file(cfg: Dict[str, Any]) -> None:
    existing_extra: list[str] = []
    managed_keys = set(_ENV_TO_CFG_MAP.keys()) | {"APP_PORT", "DATABASE_URL"}
    if ENV_PATH.exists():
        try:
            for line in ENV_PATH.read_text(encoding="utf-8-sig").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                k = stripped.split("=", 1)[0].strip()
                if k and k not in managed_keys:
                    existing_extra.append(line)
        except Exception:
            pass

    existing_vals = dotenv_values(ENV_PATH) if ENV_PATH.exists() else {}
    app_port = str(existing_vals.get("APP_PORT") or os.getenv("APP_PORT") or settings.app_port or 8081).strip()
    db_url = str(existing_vals.get("DATABASE_URL") or os.getenv("DATABASE_URL") or settings.database_url or "sqlite:///./jurnal_lokal.db").strip()

    lines = [
        "# Konfigurasi Lokal JurnalKu (Otomatis disinkronkan dari UI Pengaturan API)",
        f"APP_PORT={_format_env_value(app_port)}",
        f"DATABASE_URL={_format_env_value(db_url)}",
        "",
        f"LLM_PROVIDER_PRESET={_format_env_value(cfg.get('provider_preset', 'openai'))}",
        f"LLM_BASE_URL={_format_env_value(cfg.get('llm_base_url', ''))}",
        f"LLM_API_KEY={_format_env_value(cfg.get('llm_api_key', ''))}",
        f"LLM_MODEL={_format_env_value(cfg.get('llm_model', ''))}",
        f"HUMANIZE_MODEL={_format_env_value(cfg.get('humanize_model', ''))}",
        f"JUDGE_MODEL={_format_env_value(cfg.get('judge_model', ''))}",
        f"FORMAT_MODEL={_format_env_value(cfg.get('format_model', ''))}",
        f"SEARCH_MODEL={_format_env_value(cfg.get('search_model', ''))}",
        f"WRITING_FALLBACK_MODELS={_format_env_value(cfg.get('fallback_models', ''))}",
        f"LLM_TIMEOUT_SECONDS={_format_env_value(cfg.get('llm_timeout_seconds', 240))}",
        "",
        f"OPENALEX_API_KEY={_format_env_value(cfg.get('openalex_api_key', ''))}",
        f"CORE_API_KEY={_format_env_value(cfg.get('core_api_key', ''))}",
        f"CONTACT_EMAIL={_format_env_value(cfg.get('contact_email', 'jurnal-lokal@localhost'))}",
        "",
        f"ZOTERO_USER_ID={_format_env_value(cfg.get('zotero_user_id', ''))}",
        f"ZOTERO_API_KEY={_format_env_value(cfg.get('zotero_api_key', ''))}",
        f"ZOTERO_USERNAME={_format_env_value(cfg.get('zotero_username', ''))}",
        f"ZOTERO_COLLECTION_KEY={_format_env_value(cfg.get('zotero_collection_key', ''))}",
        f"ZOTERO_OAUTH_CLIENT_KEY={_format_env_value(cfg.get('zotero_oauth_client_key', ''))}",
        f"ZOTERO_OAUTH_CLIENT_SECRET={_format_env_value(cfg.get('zotero_oauth_client_secret', ''))}",
        f"ZOTERO_OAUTH_CALLBACK_URL={_format_env_value(cfg.get('zotero_oauth_callback_url', ''))}",
    ]
    if existing_extra:
        lines.append("")
        lines.extend(existing_extra)
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_local_settings() -> Dict[str, Any]:
    cfg = _default_config()

    if ENV_PATH.exists():
        try:
            env_vals = dotenv_values(ENV_PATH, encoding="utf-8-sig")
            for env_k, cfg_k in _ENV_TO_CFG_MAP.items():
                if env_k in env_vals and env_vals[env_k] is not None:
                    if cfg_k == "llm_timeout_seconds":
                        try:
                            cfg[cfg_k] = max(30, min(1800, int(str(env_vals[env_k]).strip())))
                        except Exception:
                            pass
                    else:
                        cfg[cfg_k] = str(env_vals[env_k]).strip()
        except Exception:
            pass

    return cfg


def is_local_endpoint(base_url: str) -> bool:
    low = (base_url or "").strip().lower()
    return low.startswith("http://localhost") or low.startswith("http://127.0.0.1") or low.startswith("https://localhost")


def requires_api_key(base_url: str, preset: str = "") -> bool:
    p = (preset or "").strip().lower()
    if p in ("ollama_local", "lmstudio_local"):
        return False
    if p == "ninerouter_local":
        return True
    low = (base_url or "").strip().lower()
    if is_local_endpoint(low) and (":11434" in low or ":1234" in low):
        return False
    return True


def is_api_configured(cfg: Optional[Dict[str, Any]] = None) -> bool:
    c = cfg or load_local_settings()
    base_url = (c.get("llm_base_url") or "").strip()
    model = (c.get("llm_model") or "").strip()
    api_key = (c.get("llm_api_key") or "").strip()
    preset = (c.get("provider_preset") or "").strip()
    if not base_url or not model:
        return False
    if api_key or not requires_api_key(base_url, preset):
        return True
    return False


def sync_runtime_settings(cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    c = cfg or load_local_settings()
    settings.llm_base_url = (c.get("llm_base_url") or "").strip()
    settings.llm_api_key = (c.get("llm_api_key") or "").strip()
    settings.llm_model = (c.get("llm_model") or "").strip()
    settings.llm_timeout_seconds = int(c.get("llm_timeout_seconds") or 240)
    settings.openalex_api_key = (c.get("openalex_api_key") or "").strip()
    settings.core_api_key = (c.get("core_api_key") or "").strip()
    settings.contact_email = (c.get("contact_email") or "jurnal-lokal@localhost").strip()

    # Mirror ke weize_* agar analyzer template .docx memakai API milik user sendiri
    settings.weize_base_url = settings.llm_base_url
    settings.weize_api_key = settings.llm_api_key
    settings.weize_format_model = (c.get("format_model") or settings.llm_model).strip()
    settings.weize_format_fallback_model = settings.llm_model

    # Sinkronkan langsung ke os.environ agar modul apa pun yang membaca env selalu up-to-date
    os.environ["LLM_PROVIDER_PRESET"] = (c.get("provider_preset") or "openai").strip()
    os.environ["LLM_BASE_URL"] = settings.llm_base_url
    os.environ["LLM_API_KEY"] = settings.llm_api_key
    os.environ["LLM_MODEL"] = settings.llm_model
    os.environ["HUMANIZE_MODEL"] = (c.get("humanize_model") or settings.llm_model).strip()
    os.environ["JUDGE_MODEL"] = (c.get("judge_model") or settings.llm_model).strip()
    os.environ["FORMAT_MODEL"] = settings.weize_format_model
    os.environ["SEARCH_MODEL"] = (c.get("search_model") or settings.llm_model).strip()
    os.environ["WRITING_FALLBACK_MODELS"] = (c.get("fallback_models") or "").strip()
    os.environ["OPENALEX_API_KEY"] = settings.openalex_api_key
    os.environ["CORE_API_KEY"] = settings.core_api_key
    os.environ["CONTACT_EMAIL"] = settings.contact_email

    # Sinkronkan Zotero Web & OAuth
    settings.zotero_user_id = (c.get("zotero_user_id") or "").strip()
    settings.zotero_api_key = (c.get("zotero_api_key") or "").strip()
    settings.zotero_collection_key = (c.get("zotero_collection_key") or "").strip()
    settings.zotero_oauth_client_key = (c.get("zotero_oauth_client_key") or "").strip()
    settings.zotero_oauth_client_secret = (c.get("zotero_oauth_client_secret") or "").strip()
    settings.zotero_oauth_callback_url = (c.get("zotero_oauth_callback_url") or "").strip()
    os.environ["ZOTERO_USER_ID"] = settings.zotero_user_id
    os.environ["ZOTERO_API_KEY"] = settings.zotero_api_key
    os.environ["ZOTERO_USERNAME"] = (c.get("zotero_username") or "").strip()
    os.environ["ZOTERO_COLLECTION_KEY"] = settings.zotero_collection_key
    os.environ["ZOTERO_OAUTH_CLIENT_KEY"] = settings.zotero_oauth_client_key
    os.environ["ZOTERO_OAUTH_CLIENT_SECRET"] = settings.zotero_oauth_client_secret
    os.environ["ZOTERO_OAUTH_CALLBACK_URL"] = settings.zotero_oauth_callback_url
    return c


def save_local_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    current = load_local_settings()
    updated = dict(current)

    plain_fields = (
        "provider_preset",
        "llm_base_url",
        "llm_model",
        "judge_model",
        "humanize_model",
        "format_model",
        "search_model",
        "fallback_models",
        "contact_email",
        "zotero_user_id",
        "zotero_username",
        "zotero_collection_key",
        "zotero_oauth_client_key",
        "zotero_oauth_callback_url",
    )
    for k in plain_fields:
        if k in payload and payload[k] is not None:
            updated[k] = str(payload[k]).strip()

    if "llm_timeout_seconds" in payload and payload["llm_timeout_seconds"] is not None:
        try:
            updated["llm_timeout_seconds"] = max(30, min(1800, int(payload["llm_timeout_seconds"])))
        except Exception:
            pass

    for secret_k in ("llm_api_key", "openalex_api_key", "core_api_key", "zotero_api_key", "zotero_oauth_client_secret"):
        clear_flag = bool(payload.get(f"clear_{secret_k}"))
        if clear_flag:
            updated[secret_k] = ""
        elif secret_k in payload and payload[secret_k] is not None:
            val = str(payload[secret_k]).strip()
            if val:
                updated[secret_k] = val

    _write_env_file(updated)
    sync_runtime_settings(updated)
    return updated


def _mask_secret(val: str) -> str:
    s = (val or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:4]}...{s[-4:]}"


def get_public_settings() -> Dict[str, Any]:
    cfg = load_local_settings()
    return {
        "provider_preset": cfg.get("provider_preset", "openai"),
        "llm_base_url": cfg.get("llm_base_url", ""),
        "llm_model": cfg.get("llm_model", ""),
        "judge_model": cfg.get("judge_model", ""),
        "humanize_model": cfg.get("humanize_model", ""),
        "format_model": cfg.get("format_model", ""),
        "search_model": cfg.get("search_model", ""),
        "fallback_models": cfg.get("fallback_models", ""),
        "llm_timeout_seconds": cfg.get("llm_timeout_seconds", 240),
        "contact_email": cfg.get("contact_email", "jurnal-lokal@localhost"),
        "has_llm_api_key": bool(cfg.get("llm_api_key")),
        "llm_api_key_masked": _mask_secret(cfg.get("llm_api_key", "")),
        "has_openalex_api_key": bool(cfg.get("openalex_api_key")),
        "openalex_api_key_masked": _mask_secret(cfg.get("openalex_api_key", "")),
        "has_core_api_key": bool(cfg.get("core_api_key")),
        "core_api_key_masked": _mask_secret(cfg.get("core_api_key", "")),
        "zotero_connected": bool(cfg.get("zotero_user_id") and cfg.get("zotero_api_key")),
        "zotero_user_id": cfg.get("zotero_user_id", ""),
        "zotero_username": cfg.get("zotero_username", ""),
        "zotero_api_key_masked": _mask_secret(cfg.get("zotero_api_key", "")),
        "zotero_oauth_enabled": bool(cfg.get("zotero_oauth_client_key") and cfg.get("zotero_oauth_client_secret")),
        "is_configured": is_api_configured(cfg),
        "presets": PROVIDER_PRESETS,
    }
