import os
import sys
from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_port: int = 8081
    contact_email: str = "jurnal-lokal@localhost"
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./jurnal_lokal.db")

    # LLM (Diisi otomatis dari local_api_settings.json atau .env)
    llm_provider: str = "openai"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_max_concurrency: int = 2
    llm_timeout_seconds: int = 240

    # Sumber Referensi
    openalex_api_key: str = ""
    core_api_key: str = ""
    crossref_enabled: bool = True
    doaj_enabled: bool = True
    bintang_pusnas_enabled: bool = True
    archive_org_enabled: bool = True
    unpaywall_enabled: bool = True

    # Pedoman
    max_source_age_years: int = 10
    min_prior_research_skripsi: int = 5
    table_font_size: int = 10

    # Kompatibilitas field lama (tidak dipakai di mode lokal)
    zotero_user_id: str = ""
    zotero_api_key: str = ""
    zotero_collection_key: str = ""
    zotero_oauth_client_key: str = ""
    zotero_oauth_client_secret: str = ""
    zotero_oauth_callback_url: str = ""
    mendeley_oauth_client_id: str = ""
    mendeley_oauth_client_secret: str = ""
    mendeley_oauth_redirect_uri: str = ""

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    admin_emails: str = ""
    cors_origins: str = "http://127.0.0.1:8081,http://localhost:8081"
    enable_api_docs: bool = True
    max_upload_mb: int = 25

    telegram_bot_token: str = ""
    telegram_admin_chat_id: str = ""
    qris_image_path: str = ""

    # Mirror BYOK untuk analyzer template .docx
    weize_base_url: str = ""
    weize_api_key: str = ""
    weize_writing_model: str = ""
    weize_humanize_model: str = ""
    weize_judge_model: str = ""
    weize_fallback_models: str = ""
    weize_format_model: str = ""
    weize_format_fallback_model: str = ""

    enable_browser_adapters: bool = False
    browser_headless: bool = True

    @field_validator(
        "contact_email",
        "llm_base_url",
        "llm_api_key",
        "llm_model",
        "openalex_api_key",
        "core_api_key",
        "weize_base_url",
        "weize_api_key",
        "weize_writing_model",
        "weize_humanize_model",
        "weize_judge_model",
        "weize_fallback_models",
        "weize_format_model",
        "weize_format_fallback_model",
        mode="before",
    )
    @classmethod
    def strip_whitespace(cls, v):
        return v.strip() if isinstance(v, str) else (v or "")

    model_config = SettingsConfigDict(
        env_file=str(_APP_DIR / ".env"),
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )


settings = Settings()
