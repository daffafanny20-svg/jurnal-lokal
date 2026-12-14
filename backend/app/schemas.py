from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any

class ProjectCreate(BaseModel):
    doc_type: str = "skripsi" # skripsi | jurnal | makalah
    research_type: Optional[str] = "literature" # kuantitatif | kualitatif | literature | rnd | mixed | null
    title: str
    theme: str
    keywords: List[str] = []
    research_questions: List[str] = []
    language: str = "id"
    level: str = "S1"
    faculty: Optional[str] = None
    author_name: Optional[str] = None
    student_id: Optional[str] = None
    study_program: Optional[str] = None
    university: Optional[str] = None
    city: Optional[str] = None
    month_year: Optional[str] = None
    advisor_1: Optional[str] = None
    advisor_2: Optional[str] = None
    course_name: Optional[str] = None
    journal_authors: Optional[List[Dict[str, Any]]] = None
    citation_manager: Optional[str] = None

class ProjectResearchQuestionsUpdate(BaseModel):
    research_questions: List[str] = []

class ProjectStatusUpdate(BaseModel):
    status: str = "completed"

class ProjectCitationManagerUpdate(BaseModel):
    citation_manager: str = "zotero" # zotero | mendeley

class ProjectResponse(ProjectCreate):
    id: int
    status: str
    project_settings: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)

class SearchRequest(BaseModel):
    query: str
    year_from: Optional[int] = 2015
    language: Optional[str] = None
    limit_per_adapter: int = 10
