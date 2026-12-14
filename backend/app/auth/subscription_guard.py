from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from backend.app.models import UserProfile

PLAN_SPECS: Dict[str, Dict[str, Any]] = {
    "ultra": {
        "code": "ultra",
        "name": "Lokal Tanpa Batas",
        "allowed_doc_types": ["jurnal"],
        "custom_template_access": True,
    }
}


def resolve_effective_plan(db: Session, user: Optional[UserProfile]) -> Optional[UserProfile]:
    return user


def build_plan_summary(db: Session, user: Optional[UserProfile]) -> Dict[str, Any]:
    return {
        "plan": "ultra",
        "name": "Lokal Tanpa Batas",
        "is_local": True,
        "allowed_doc_types": ["jurnal"],
        "custom_template_access": True,
    }


def record_usage(*args, **kwargs) -> None:
    return None


def require_active_plan(*args, **kwargs) -> None:
    return None


def require_doc_type_access(*args, **kwargs) -> None:
    return None


def require_writing_quota(*args, **kwargs) -> None:
    return None


def require_continue_draft_quota(*args, **kwargs) -> None:
    return None


def require_custom_template_access(*args, **kwargs) -> None:
    return None


def require_paraphrase_quota(*args, **kwargs) -> None:
    return None


def require_weize_paraphrase_quota(*args, **kwargs) -> None:
    return None


def require_premium_writing_quota(*args, **kwargs) -> None:
    return None


def require_assignment_quota(*args, **kwargs) -> None:
    return None


def require_critical_q_quota(*args, **kwargs) -> None:
    return None


def require_ppt_access(*args, **kwargs) -> None:
    return None


def require_ppt_quota(*args, **kwargs) -> None:
    return None


def require_and_record_project_creation_quota(*args, **kwargs) -> None:
    return None


def require_and_record_continue_quota(*args, **kwargs) -> None:
    return None


def require_and_record_writing_quota(*args, **kwargs) -> None:
    return None


def require_and_record_premium_writing_quota(*args, **kwargs) -> None:
    return None


def _require_authenticated_if_enabled(*args, **kwargs) -> None:
    return None

