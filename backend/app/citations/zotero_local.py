import httpx
from typing import Any, List, Optional, Dict
from backend.app.citations.zotero_web import ZoteroWebClient, build_zotero_client_for_user


class ZoteroLocalClient:
    def __init__(self, local_urls: Optional[List[str]] = None, user: Any = None):
        self.endpoints = local_urls or [
            "http://host.docker.internal:23119/better-bibtex/import",
            "http://127.0.0.1:23119/better-bibtex/import",
        ]
        self._user = user
        self._builder = ZoteroWebClient(user_id="", api_key="")

    async def push_sources(self, sources: List[Any]) -> Dict[str, Any]:
        if not sources:
            return {"ok": True, "synced": 0, "errors": []}

        items = []
        web_chk = build_zotero_client_for_user(self._user)
        async with httpx.AsyncClient(timeout=12.0) as chk_client:
            for src in sources:
                z_item = self._builder.build_zotero_item(src)
                if web_chk.is_configured:
                    try:
                        if await web_chk._exists_in_zotero(chk_client, z_item):
                            continue
                    except Exception:
                        pass
                z_item.pop("collections", None)
                items.append(z_item)

        if not items:
            return {"ok": True, "synced": 0, "skipped": len(sources), "errors": []}

        errors: List[str] = []
        async with httpx.AsyncClient(timeout=12.0) as client:
            for endpoint in self.endpoints:
                try:
                    res = await client.post(
                        endpoint,
                        json=items,
                        headers={"Content-Type": "application/json"},
                    )
                    if res.status_code in (200, 201, 204):
                        return {"ok": True, "synced": len(items), "errors": []}
                    errors.append(f"{endpoint} -> HTTP {res.status_code}")
                except Exception as e:
                    errors.append(f"{endpoint} -> {str(e)}")

        return {"ok": False, "synced": 0, "errors": errors}

    async def push_source(self, source: Any) -> bool:
        res = await self.push_sources([source])
        return res["ok"] and res["synced"] > 0
