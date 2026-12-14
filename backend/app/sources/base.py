from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any

class AuthorDTO(BaseModel):
    given: Optional[str] = None
    family: Optional[str] = None

class SourceDTO(BaseModel):
    id: Optional[int] = None
    doi: Optional[str] = None
    title: str
    authors: List[AuthorDTO] = []
    year: Optional[int] = None
    type: str = "journal-article"
    venue: Optional[str] = None
    volume: Optional[str] = None
    issue: Optional[str] = None
    pages: Optional[str] = None
    publisher: Optional[str] = None
    city: Optional[str] = None
    url: Optional[str] = None
    oa_url: Optional[str] = None
    abstract: Optional[str] = None
    language: Optional[str] = "id"
    cited_by_count: int = 0
    origin_db: str
    external_id: Optional[str] = None
    flags: Dict[str, Any] = Field(default_factory=dict)
    raw: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(from_attributes=True)
