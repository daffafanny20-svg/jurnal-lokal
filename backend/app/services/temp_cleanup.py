"""Pembersih berkala file ekspor & file sementara agar disk VPS (20 GB NVMe) tetap lega.

Hanya membersihkan file sementara/ekspor yang masuk allowlist dan usianya melebihi batas (default 24 jam).
Tidak pernah menyentuh file permanen: billing/qris, cover_logos, payment_proofs, project_assets, maupun PDF sumber user.
"""

from __future__ import annotations

import asyncio
import fnmatch
import os
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

_CLEANUP_TASK: Optional[asyncio.Task] = None

# (relative_dir, tuple_of_allowed_glob_patterns)
_TEMP_TARGET_RULES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("exports", ("project_*.docx", "zotero_sync_project_*.bib", "*.tmp")),
    (os.path.join("backend", "data", "assignment_exports"), ("assignment_*.docx", "assignment_*.pdf")),
    (os.path.join("backend", "data", "pdfs"), ("tmp_extract_*",)),
    (os.path.join("backend", "data", "ppt_exports"), ("*.pptx", "*.owner")),
)


def cleanup_expired_temp_files(
    max_age_hours: float = 24.0,
    base_dir: Optional[Path] = None,
) -> Dict[str, int]:
    """Hapus file sementara/ekspor allowlist yang lebih tua dari max_age_hours."""
    root = Path(base_dir).resolve() if base_dir is not None else Path.cwd().resolve()
    cutoff = time.time() - max(0.0, float(max_age_hours)) * 3600.0
    deleted = 0
    freed_bytes = 0

    for rel_dir, patterns in _TEMP_TARGET_RULES:
        target_dir = root / rel_dir
        if not target_dir.is_dir():
            continue
        try:
            entries = list(target_dir.iterdir())
        except OSError:
            continue
        for entry in entries:
            try:
                if not entry.is_file():
                    continue
                fname = entry.name
                if not any(fnmatch.fnmatch(fname, pat) for pat in patterns):
                    continue
                st = entry.stat()
                if st.st_mtime < cutoff:
                    size = st.st_size
                    entry.unlink()
                    deleted += 1
                    freed_bytes += size
            except OSError:
                continue

    return {"deleted": deleted, "freed_bytes": freed_bytes}


async def _cleanup_loop(interval_seconds: int, max_age_hours: float) -> None:
    try:
        # Jalankan 1x segera setelah startup (di thread terpisah agar tidak memblokir event loop)
        res = await asyncio.to_thread(cleanup_expired_temp_files, max_age_hours)
        if res["deleted"] > 0:
            mb = res["freed_bytes"] / (1024 * 1024)
            print(f"[TempCleanup] Startup membersihkan {res['deleted']} file sementara ({mb:.2f} MB).", flush=True)
        while True:
            await asyncio.sleep(max(300, int(interval_seconds)))
            res = await asyncio.to_thread(cleanup_expired_temp_files, max_age_hours)
            if res["deleted"] > 0:
                mb = res["freed_bytes"] / (1024 * 1024)
                print(f"[TempCleanup] Membersihkan {res['deleted']} file sementara ({mb:.2f} MB).", flush=True)
    except asyncio.CancelledError:
        return
    except Exception as exc:
        print(f"[TempCleanup Warning] {exc}", flush=True)


def start_temp_cleanup_task(interval_seconds: int = 6 * 3600, max_age_hours: float = 24.0) -> None:
    global _CLEANUP_TASK
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    if _CLEANUP_TASK is not None and not _CLEANUP_TASK.done():
        return
    try:
        loop = asyncio.get_running_loop()
        _CLEANUP_TASK = loop.create_task(_cleanup_loop(interval_seconds, max_age_hours))
    except RuntimeError:
        pass


async def stop_temp_cleanup_task() -> None:
    global _CLEANUP_TASK
    if _CLEANUP_TASK is not None and not _CLEANUP_TASK.done():
        _CLEANUP_TASK.cancel()
        try:
            await _CLEANUP_TASK
        except asyncio.CancelledError:
            pass
    _CLEANUP_TASK = None
