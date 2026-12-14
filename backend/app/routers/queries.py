from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from backend.app.auth.subscription_guard import _require_authenticated_if_enabled
from backend.app.auth.supabase_auth import get_current_user_optional
from backend.app.models import UserProfile
from backend.app.sources.query_gen.generator import QueryGenerator

router = APIRouter(prefix="/api/queries", tags=["queries"])

class QueryGenRequest(BaseModel):
    title: str
    theme: str
    keywords: Optional[List[str]] = []

@router.post("/generate")
async def generate_search_queries(
    req: QueryGenRequest,
    current_user: Optional[UserProfile] = Depends(get_current_user_optional),
):
    _require_authenticated_if_enabled(current_user)
    gen = QueryGenerator()
    result = await gen.generate_queries(title=req.title, theme=req.theme, keywords=req.keywords)
    return result
