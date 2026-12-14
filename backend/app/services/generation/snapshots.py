import re
import os as _snap_os
import json as _snap_json
import uuid as _snap_uuid
from datetime import datetime as _snap_dt
from typing import Optional as _SnapOpt

_SNAPSHOT_DIR = _snap_os.path.join("backend", "data", "snapshots")
_MAX_SNAPSHOTS_PER_NODE = 5


def _snapshot_file_path(project_id: int, node_id: int) -> str:
    _snap_os.makedirs(_SNAPSHOT_DIR, exist_ok=True)
    return _snap_os.path.join(_SNAPSHOT_DIR, f"p{int(project_id)}_n{int(node_id)}.json")


def _load_node_snapshots(project_id: int, node_id: int) -> list:
    fp = _snapshot_file_path(project_id, node_id)
    if not _snap_os.path.exists(fp):
        return []
    try:
        with open(fp, "r", encoding="utf-8") as f:
            data = _snap_json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_node_snapshots(project_id: int, node_id: int, items: list) -> None:
    fp = _snapshot_file_path(project_id, node_id)
    with open(fp, "w", encoding="utf-8") as f:
        _snap_json.dump(items[:_MAX_SNAPSHOTS_PER_NODE], f, ensure_ascii=False, indent=2)


def _record_node_snapshot(project_id: int, node_id: int, content_md: str, label: str = "Snapshot") -> list:
    txt = str(content_md or "")
    items = _load_node_snapshots(project_id, node_id)
    if not txt.strip():
        return items
    # Hindari duplikasi jika isi identik dengan snapshot terbaru
    if items and (items[0].get("content_md") or "").strip() == txt.strip():
        return items
    words = len(txt.strip().split())
    preview = re.sub(r"\s+", " ", txt.strip())[:140]
    entry = {
        "id": _snap_uuid.uuid4().hex[:10],
        "label": (label or "Snapshot").strip()[:80],
        "created_at": _snap_dt.now().strftime("%d %b %Y, %H:%M:%S"),
        "word_count": words,
        "preview": preview,
        "content_md": txt,
    }
    items.insert(0, entry)
    items = items[:_MAX_SNAPSHOTS_PER_NODE]
    _save_node_snapshots(project_id, node_id, items)
    return items
