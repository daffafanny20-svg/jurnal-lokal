# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_all

datas = [
    ("frontend", "frontend"),
    (".env.example", "."),
]
if os.path.exists("fonts"):
    datas.append(("fonts", "fonts"))
if os.path.exists(os.path.join("backend", "app", "writing", "humanizer_rules.md")):
    datas.append((os.path.join("backend", "app", "writing", "humanizer_rules.md"), os.path.join("backend", "app", "writing")))

binaries = []
hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "sqlalchemy.dialects.sqlite",
    "pydantic_settings",
    "email.mime.multipart",
    "multipart",
    "bs4",
    "lxml",
    "lxml.etree",
    "rapidfuzz",
    "rank_bm25",
    "openpyxl",
    "mammoth",
    "pypdf",
    "webview",
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "clr",
    "pythonnet",
]

for pkg in ("curl_cffi", "docx", "pymupdf", "webview"):
    try:
        p_datas, p_bins, p_hidden = collect_all(pkg)
        datas += p_datas
        binaries += p_bins
        hiddenimports += p_hidden
    except Exception:
        pass

a = Analysis(
    ["run_desktop.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "sklearn",
        "scikit-learn",
        "xarray",
        "av",
        "ctranslate2",
        "faster_whisper",
        "torch",
        "torchvision",
        "torchaudio",
        "tensorflow",
        "keras",
        "psycopg",
        "psycopg_binary",
        "psycopg2",
        "pptx",
        "svgwrite",
        "pingouin",
        "pytest",
        "IPython",
        "jupyter",
        "notebook",
        "tkinter",
        "PyQt5",
        "PyQt6",
        "PySide6",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="JurnalKuLokal",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join("frontend", "favicon.ico") if os.path.exists(os.path.join("frontend", "favicon.ico")) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="JurnalKuLokal",
)
