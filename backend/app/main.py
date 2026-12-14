import sys
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from backend.app.config import settings
from backend.app.db import Base, engine
from backend.app.llm.local_settings import is_api_configured, sync_runtime_settings
from backend.app.routers import (
    export,
    generate,
    local_settings,
    outline,
    project_sources,
    projects,
    queries,
    research_inputs,
    search,
    sources_ingest,
    zotero_local_connect,
)

BASE_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
FRONTEND_DIR = (BUNDLE_DIR / "frontend") if (BUNDLE_DIR / "frontend").exists() else (BASE_DIR / "frontend")
EXPORTS_DIR = BASE_DIR / "exports"
DATA_DIR = BASE_DIR / "backend" / "data"


@asynccontextmanager
async def lifespan(app: FastAPI):
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sync_runtime_settings()
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="JurnalKu Lokal",
    description="Sistem Penulisan Artikel Jurnal Ilmiah 100% Lokal (BYOK)",
    version="1.0.0",
    docs_url="/docs" if settings.enable_api_docs else None,
    redoc_url="/redoc" if settings.enable_api_docs else None,
    lifespan=lifespan,
)

cors_list = [o.strip() for o in (settings.cors_origins or "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_list or ["http://127.0.0.1:8081", "http://localhost:8081"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_json_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": f"Kesalahan server lokal: {type(exc).__name__} - {exc}"},
    )


app.include_router(local_settings.router)
app.include_router(zotero_local_connect.router)
app.include_router(projects.router)
app.include_router(outline.router)
app.include_router(generate.router)
app.include_router(export.router)
app.include_router(search.router)
app.include_router(project_sources.router)
app.include_router(sources_ingest.router)
app.include_router(queries.router)
app.include_router(research_inputs.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "mode": "jurnal_lokal",
        "api_configured": is_api_configured(),
    }


EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/exports", StaticFiles(directory=str(EXPORTS_DIR)), name="exports")
app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")
if (FRONTEND_DIR / "vendor").exists():
    app.mount("/vendor", StaticFiles(directory=str(FRONTEND_DIR / "vendor")), name="vendor")


@app.get("/favicon.svg")
def favicon_svg():
    return FileResponse(str(FRONTEND_DIR / "favicon.svg"))


@app.get("/favicon.png")
def favicon_png():
    return FileResponse(str(FRONTEND_DIR / "favicon.png"))


@app.get("/favicon.ico")
def favicon_ico():
    return FileResponse(str(FRONTEND_DIR / "favicon.ico"))


@app.get("/apple-touch-icon.png")
def apple_touch_icon():
    return FileResponse(str(FRONTEND_DIR / "apple-touch-icon.png"))


@app.get("/")
def serve_index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))
