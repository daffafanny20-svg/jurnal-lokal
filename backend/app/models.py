from sqlalchemy import Column, Integer, String, Text, Boolean, JSON, TIMESTAMP, ForeignKey, Float
from sqlalchemy.sql import func
from backend.app.db import Base

class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(64), nullable=True, index=True)
    doc_type = Column(String(50), nullable=False) # skripsi | jurnal | makalah
    research_type = Column(String(50), nullable=True) # kuantitatif | kualitatif | literature | rnd | mixed
    title = Column(Text, nullable=False)
    theme = Column(Text, nullable=False)
    keywords = Column(JSON, default=list)
    language = Column(String(10), default="id")
    level = Column(String(20), default="S1")
    faculty = Column(String(100), nullable=True)
    author_name = Column(String(255), nullable=True)
    student_id = Column(String(50), nullable=True)
    study_program = Column(String(255), nullable=True)
    university = Column(String(255), nullable=True)
    city = Column(String(255), nullable=True)
    month_year = Column(String(50), nullable=True)
    advisor_1 = Column(String(255), nullable=True)
    advisor_2 = Column(String(255), nullable=True)
    project_settings = Column(JSON, default=dict)
    status = Column(String(50), default="draft")
    created_at = Column(TIMESTAMP, server_default=func.now())
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())

class Source(Base):
    __tablename__ = "sources"

    id = Column(Integer, primary_key=True, index=True)
    doi = Column(String(255), unique=True, nullable=True, index=True)
    title = Column(Text, nullable=False)
    authors = Column(JSON, default=list)
    year = Column(Integer, nullable=True)
    type = Column(String(50), default="journal-article")
    venue = Column(String(255), nullable=True)
    volume = Column(String(50), nullable=True)
    issue = Column(String(50), nullable=True)
    pages = Column(String(50), nullable=True)
    publisher = Column(String(255), nullable=True)
    city = Column(String(255), nullable=True)
    url = Column(Text, nullable=True)
    oa_url = Column(Text, nullable=True)
    abstract = Column(Text, nullable=True)
    language = Column(String(10), default="id")
    cited_by_count = Column(Integer, default=0)
    origin_db = Column(String(50), nullable=False)
    external_id = Column(String(255), nullable=True)
    flags = Column(JSON, default=dict)
    raw = Column(JSON, default=dict)
    created_at = Column(TIMESTAMP, server_default=func.now())

class ProjectSource(Base):
    __tablename__ = "project_sources"

    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    source_id = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True)
    state = Column(String(50), default="candidate") # candidate | selected | rejected
    role = Column(String(50), default="teori") # teori | penelitian_terdahulu | metode | data | lain
    relevance_score = Column(Float, default=0.0)
    score_breakdown = Column(JSON, default=dict)
    llm_reason = Column(Text, nullable=True)
    user_note = Column(Text, nullable=True)
    manual_page_hints = Column(JSON, default=dict)
from sqlalchemy import Column, Integer, String, Text, Boolean, JSON, TIMESTAMP, ForeignKey
from backend.app.db import Base

class OutlineNode(Base):
    __tablename__ = "outline_nodes"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    parent_id = Column(Integer, nullable=True)
    order = Column(Integer, default=0)
    numbering_style = Column(String(50), default="roman")
    title = Column(Text, nullable=False)
    kind = Column(String(50), default="chapter") # front | chapter | section | subsection
    guidance = Column(Text, nullable=True)
    target_words = Column(Integer, default=500)
    locked = Column(Boolean, default=False)
from sqlalchemy.sql import func

class SectionContent(Base):
    __tablename__ = "section_contents"

    node_id = Column(Integer, ForeignKey("outline_nodes.id", ondelete="CASCADE"), primary_key=True)
    content_md = Column(Text, default="")
    status = Column(String(50), default="pending") # pending | generating | done | edited | error
    version = Column(Integer, default=1)
    model_used = Column(String(100), nullable=True)
    warnings = Column(JSON, default=list)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())


class UserProfile(Base):
    __tablename__ = "user_profiles"

    user_id = Column(String(64), primary_key=True, index=True)
    email = Column(String(255), nullable=False, index=True)
    full_name = Column(String(255), nullable=True)
    student_id = Column(String(50), nullable=True)
    faculty = Column(String(150), nullable=True)
    study_program = Column(String(255), nullable=True)
    university = Column(String(255), nullable=True)
    city = Column(String(150), nullable=True)
    role = Column(String(30), default="user")
    plan = Column(String(30), default="free")
    plan_expires_at = Column(TIMESTAMP, nullable=True)
    zotero_user_id = Column(String(64), nullable=True)
    zotero_username = Column(String(120), nullable=True)
    zotero_api_key = Column(String(255), nullable=True)
    zotero_collection_key = Column(String(64), nullable=True)
    mendeley_profile_id = Column(String(64), nullable=True)
    mendeley_display_name = Column(String(160), nullable=True)
    mendeley_access_token = Column(Text, nullable=True)
    mendeley_refresh_token = Column(Text, nullable=True)
    mendeley_token_expires_at = Column(TIMESTAMP, nullable=True)
    created_at = Column(TIMESTAMP, server_default=func.now())
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())


class UsageLog(Base):
    __tablename__ = "usage_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(64), nullable=False, index=True)
    action = Column(String(50), nullable=False, index=True)
    units = Column(Integer, default=1)
    created_at = Column(TIMESTAMP, server_default=func.now(), index=True)


class SubscriptionOrder(Base):
    __tablename__ = "subscription_orders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(64), nullable=False, index=True)
    user_email = Column(String(255), nullable=False)
    target_plan = Column(String(30), nullable=False)
    amount_idr = Column(Integer, nullable=False)
    status = Column(String(30), default="pending", index=True)
    note = Column(Text, nullable=True)
    proof_path = Column(String(255), nullable=True)
    created_at = Column(TIMESTAMP, server_default=func.now())
    paid_at = Column(TIMESTAMP, nullable=True)


class PptTemplate(Base):
    __tablename__ = "ppt_templates"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(120), nullable=False)
    description = Column(String(255), nullable=False)
    tier = Column(String(16), nullable=False, default="pro", index=True)
    category = Column(String(32), nullable=False, default="akademik", index=True)
    config_json = Column(Text, nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(TIMESTAMP, server_default=func.now())
