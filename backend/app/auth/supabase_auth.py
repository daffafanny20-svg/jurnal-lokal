from typing import Any, Dict, Optional
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from backend.app.db import get_db
from backend.app.models import Project, UserProfile


def is_supabase_auth_enabled() -> bool:
    return False


async def get_current_user_optional(
    request: Request,
) -> Optional[UserProfile]:
    return None


async def get_current_user(
    request: Request,
) -> Optional[UserProfile]:
    return None


async def require_admin(
    request: Request,
) -> Optional[UserProfile]:
    return None


def assert_project_owner(
    project: Project,
    current_user: Optional[UserProfile] = None,
) -> None:
    return None


def require_project_access(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Proyek jurnal tidak ditemukan.")
    return project


def require_active_plan_for_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
) -> Project:
    return require_project_access(project_id=project_id, db=db, current_user=current_user)


def serialize_user_profile(profile: UserProfile, db: Optional[Session] = None) -> Dict[str, Any]:
    return {
        "user_id": getattr(profile, "user_id", "local-user"),
        "email": getattr(profile, "email", "jurnal-lokal@localhost"),
        "full_name": getattr(profile, "full_name", "") or "",
        "role": "admin",
        "plan": "ultra",
    }


def upsert_user_profile(
    db: Session,
    user_id: str,
    email: str,
    meta: Optional[Dict[str, Any]] = None,
    overwrite_existing: bool = False,
) -> Optional[UserProfile]:
    return None
