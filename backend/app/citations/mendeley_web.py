import re
import urllib.parse
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
import httpx
from backend.app.config import settings

MENDELEY_AUTHORIZE_URL = "https://api.mendeley.com/oauth/authorize"
MENDELEY_TOKEN_URL = "https://api.mendeley.com/oauth/token"
MENDELEY_PROFILE_URL = "https://api.mendeley.com/profiles/me"
MENDELEY_DOCUMENTS_URL = "https://api.mendeley.com/documents"

MENDELEY_DOC_CONTENT_TYPE = "application/vnd.mendeley-document.1+json"
MENDELEY_PROFILE_ACCEPT = "application/vnd.mendeley-profiles.1+json"


def is_mendeley_oauth_configured() -> bool:
    return bool(
        (getattr(settings, "mendeley_oauth_client_id", "") or "").strip()
        and (getattr(settings, "mendeley_oauth_client_secret", "") or "").strip()
    )


def build_mendeley_authorize_url(redirect_uri: str, state: str) -> str:
    client_id = (getattr(settings, "mendeley_oauth_client_id", "") or "").strip()
    if not client_id:
        raise ValueError("MENDELEY_OAUTH_CLIENT_ID belum dikonfigurasi.")
    params = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "all",
            "state": state,
        }
    )
    return f"{MENDELEY_AUTHORIZE_URL}?{params}"


def _compute_expires_at(expires_in: Any) -> datetime:
    try:
        sec = max(60, int(expires_in or 3600))
    except Exception:
        sec = 3600
    return datetime.utcnow() + timedelta(seconds=sec)


async def mendeley_oauth_exchange_code(code: str, redirect_uri: str) -> Dict[str, Any]:
    """Tukar authorization_code Mendeley OAuth 2.0 menjadi access_token, refresh_token, dan profil user."""
    client_id = (getattr(settings, "mendeley_oauth_client_id", "") or "").strip()
    client_secret = (getattr(settings, "mendeley_oauth_client_secret", "") or "").strip()
    if not client_id or not client_secret:
        raise ValueError("MENDELEY_OAUTH_CLIENT_ID / MENDELEY_OAUTH_CLIENT_SECRET belum diisi di .env.")

    async with httpx.AsyncClient(timeout=20.0) as client:
        tok_res = await client.post(
            MENDELEY_TOKEN_URL,
            auth=(client_id, client_secret),
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
            headers={"Accept": "application/json"},
        )
        if tok_res.status_code != 200:
            raise RuntimeError(f"Mendeley token exchange gagal ({tok_res.status_code}): {tok_res.text[:250]}")

        tok_data = tok_res.json() if tok_res.content else {}
        access_token = str(tok_data.get("access_token") or "").strip()
        refresh_token = str(tok_data.get("refresh_token") or "").strip()
        if not access_token:
            raise RuntimeError("Respons Mendeley tidak menyertakan access_token.")

        expires_at = _compute_expires_at(tok_data.get("expires_in"))

        prof_res = await client.get(
            MENDELEY_PROFILE_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": MENDELEY_PROFILE_ACCEPT,
            },
        )
        if prof_res.status_code != 200:
            raise RuntimeError(f"Gagal membaca profil Mendeley ({prof_res.status_code}): {prof_res.text[:200]}")

        prof_data = prof_res.json() if prof_res.content else {}
        profile_id = str(prof_data.get("id") or "").strip()
        first_name = str(prof_data.get("first_name") or "").strip()
        last_name = str(prof_data.get("last_name") or "").strip()
        display_name = (
            str(prof_data.get("display_name") or "").strip()
            or " ".join(p for p in (first_name, last_name) if p).strip()
            or str(prof_data.get("email") or "").strip()
            or profile_id
        )
        if not profile_id:
            raise RuntimeError("Profil Mendeley tidak memiliki ID yang valid.")

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "expires_at": expires_at,
            "profile_id": profile_id,
            "display_name": display_name,
        }


async def mendeley_oauth_refresh_token(refresh_token: str) -> Dict[str, Any]:
    """Perbarui access_token Mendeley OAuth 2.0 memakai refresh_token."""
    client_id = (getattr(settings, "mendeley_oauth_client_id", "") or "").strip()
    client_secret = (getattr(settings, "mendeley_oauth_client_secret", "") or "").strip()
    if not client_id or not client_secret:
        raise ValueError("MENDELEY_OAUTH_CLIENT_ID / MENDELEY_OAUTH_CLIENT_SECRET belum diisi di .env.")

    form_data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    redir = (getattr(settings, "mendeley_oauth_redirect_uri", "") or "").strip()
    if redir:
        form_data["redirect_uri"] = redir

    async with httpx.AsyncClient(timeout=20.0) as client:
        res = await client.post(
            MENDELEY_TOKEN_URL,
            auth=(client_id, client_secret),
            data=form_data,
            headers={"Accept": "application/json"},
        )
        if res.status_code != 200:
            raise RuntimeError(f"Refresh token Mendeley gagal ({res.status_code}): {res.text[:250]}")

        data = res.json() if res.content else {}
        access_token = str(data.get("access_token") or "").strip()
        new_refresh = str(data.get("refresh_token") or refresh_token).strip()
        if not access_token:
            raise RuntimeError("Respons refresh token Mendeley tidak menyertakan access_token.")

        return {
            "access_token": access_token,
            "refresh_token": new_refresh,
            "expires_at": _compute_expires_at(data.get("expires_in")),
        }


def _normalize_title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def _normalize_doi(doi: str) -> str:
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", (doi or "").strip(), flags=re.I).strip().lower()


class MendeleyWebClient:
    """Klien Mendeley Web API v1 per-user (OAuth 2.0) dengan auto-refresh token & deduplikasi."""

    def __init__(
        self,
        profile_id: Optional[str] = None,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
        token_expires_at: Optional[datetime] = None,
        user: Any = None,
        db: Any = None,
    ):
        self.user = user
        self.db = db
        self.profile_id = (profile_id or "").strip()
        self.access_token = (access_token or "").strip()
        self.refresh_token = (refresh_token or "").strip()
        self.token_expires_at = token_expires_at

    @property
    def is_configured(self) -> bool:
        return bool(self.profile_id and (self.access_token or self.refresh_token))

    def _is_token_expiring(self) -> bool:
        if not self.access_token:
            return True
        if not self.token_expires_at:
            return False
        now = datetime.utcnow()
        exp = self.token_expires_at
        if getattr(exp, "tzinfo", None) is not None:
            exp = exp.replace(tzinfo=None)
        return now >= (exp - timedelta(seconds=90))

    async def ensure_valid_access_token(self, force_refresh: bool = False) -> str:
        if not self.is_configured:
            raise RuntimeError("Akun Mendeley belum tersambung.")
        if not force_refresh and not self._is_token_expiring():
            return self.access_token
        if not self.refresh_token:
            if self.access_token and not force_refresh:
                return self.access_token
            raise RuntimeError("Sesi Mendeley telah berakhir. Silakan sambungkan ulang akun Mendeley di Profil.")

        refreshed = await mendeley_oauth_refresh_token(self.refresh_token)
        self.access_token = refreshed["access_token"]
        self.refresh_token = refreshed["refresh_token"]
        self.token_expires_at = refreshed["expires_at"]
        if self.user is not None:
            self.user.mendeley_access_token = self.access_token
            self.user.mendeley_refresh_token = self.refresh_token
            self.user.mendeley_token_expires_at = self.token_expires_at
            if self.db is not None:
                try:
                    self.db.commit()
                except Exception:
                    self.db.rollback()
        return self.access_token

    def _headers(self, token: str) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": MENDELEY_DOC_CONTENT_TYPE,
            "Accept": MENDELEY_DOC_CONTENT_TYPE,
        }

    def build_mendeley_document(self, source: Any) -> Dict[str, Any]:
        src_dict = source if isinstance(source, dict) else getattr(source, "__dict__", {})

        def get_val(key: str, default: Any = None) -> Any:
            val = src_dict.get(key, default) if isinstance(src_dict, dict) else getattr(src_dict, key, default)
            return default if val is None else val

        raw_meta = get_val("raw", {}) if isinstance(get_val("raw", {}), dict) else {}
        flags_meta = get_val("flags", {}) if isinstance(get_val("flags", {}), dict) else {}

        stype = str(get_val("type", "journal-article") or "journal-article").lower().strip()
        title = str(get_val("title", "Tanpa Judul") or "Tanpa Judul").strip()
        is_statute = stype in ("statute", "legislation", "regulation") or bool(
            re.match(
                r"^(Undang-Undang|UU\s+No|Peraturan\s+Pemerintah|PP\s+No|Peraturan\s+Komisi|Peraturan\s+KPPU|Peraturan\s+Presiden|Perpres|Peraturan\s+Menteri|Permen)",
                title,
                re.I,
            )
        )
        is_interview = bool(flags_meta.get("is_interview")) or stype in ("interview", "wawancara")

        type_map = {
            "journal-article": "journal",
            "journalarticle": "journal",
            "article": "journal",
            "book": "book",
            "monograph": "book",
            "book-chapter": "book_section",
            "booksection": "book_section",
            "thesis": "thesis",
            "dissertation": "thesis",
            "proceedings": "conference_proceedings",
            "proceedings-article": "conference_proceedings",
            "conferencepaper": "conference_proceedings",
            "report": "report",
            "newspaper-article": "newspaper_article",
            "newspaperarticle": "newspaper_article",
            "newspaper": "newspaper_article",
            "web": "web_page",
            "webpage": "web_page",
            "case": "case",
            "statute": "statute",
            "legislation": "statute",
            "regulation": "statute",
        }
        if is_statute:
            m_type = "statute"
        elif is_interview:
            m_type = "newspaper_article"
        else:
            m_type = type_map.get(stype, "journal")

        authors_raw = get_val("authors", []) or []
        authors: List[Dict[str, str]] = []
        for a in authors_raw:
            if isinstance(a, dict):
                given = str(a.get("given") or a.get("first_name") or "").strip()
                family = str(a.get("family") or a.get("last_name") or a.get("name") or "").strip()
                if family or given:
                    entry: Dict[str, str] = {"last_name": family or given}
                    if given and family:
                        entry["first_name"] = given
                    authors.append(entry)
            elif isinstance(a, str) and a.strip():
                parts = a.strip().split()
                if len(parts) > 1:
                    authors.append({"first_name": " ".join(parts[:-1]), "last_name": parts[-1]})
                else:
                    authors.append({"last_name": parts[0]})

        doc: Dict[str, Any] = {
            "title": title,
            "type": m_type,
        }
        if authors:
            doc["authors"] = authors

        year_raw = get_val("year", None)
        if year_raw is not None:
            m_yr = re.search(r"(19|20)\d{2}", str(year_raw))
            if m_yr:
                doc["year"] = int(m_yr.group(0))

        venue = str(get_val("venue", "") or get_val("journal", "") or "").strip()
        publisher = str(get_val("publisher", "") or "").strip()
        city = str(get_val("city", "") or "").strip()
        volume = str(get_val("volume", "") or "").strip()
        issue = str(get_val("issue", "") or "").strip()
        pages = str(get_val("pages", "") or "").strip()
        abstract = str(get_val("abstract", "") or "").strip()
        url = str(get_val("oa_url", "") or get_val("url", "") or "").strip()

        if venue and m_type != "book":
            doc["source"] = venue
        if publisher:
            doc["publisher"] = publisher
        if city:
            doc["city"] = city
        if volume:
            doc["volume"] = volume
        if issue:
            doc["issue"] = issue
        if pages:
            doc["pages"] = pages
        if abstract:
            doc["abstract"] = abstract[:4000]
        if url.startswith(("http://", "https://")):
            doc["websites"] = [url]

        identifiers: Dict[str, str] = {}
        doi_clean = _normalize_doi(str(get_val("doi", "") or ""))
        if doi_clean:
            identifiers["doi"] = doi_clean
        isbn = str(get_val("isbn", "") or raw_meta.get("isbn") or flags_meta.get("isbn") or "").strip()
        if isbn:
            identifiers["isbn"] = isbn
        issn = str(get_val("issn", "") or raw_meta.get("issn") or "").strip()
        if issn:
            identifiers["issn"] = issn
        if identifiers:
            doc["identifiers"] = identifiers

        return doc

    async def _fetch_existing_index(
        self,
        client: httpx.AsyncClient,
        token: str,
    ) -> Tuple[Dict[str, str], Dict[str, str]]:
        """Ambil daftar dokumen existing di akun Mendeley user untuk mencegah duplikasi dan menemukan UUID."""
        doi_map: Dict[str, str] = {}
        title_map: Dict[str, str] = {}
        try:
            res = await client.get(
                MENDELEY_DOCUMENTS_URL,
                params={"view": "bib", "limit": 200},
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": MENDELEY_DOC_CONTENT_TYPE,
                },
            )
            if res.status_code != 200:
                return doi_map, title_map
            items = res.json() if res.content else []
            if isinstance(items, list):
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    doc_id = str(it.get("id") or "").strip()
                    if not doc_id:
                        continue
                    idents = it.get("identifiers") if isinstance(it.get("identifiers"), dict) else {}
                    d_key = _normalize_doi(str(idents.get("doi") or ""))
                    if d_key:
                        doi_map[d_key] = doc_id
                    t_key = _normalize_title_key(str(it.get("title") or ""))
                    if t_key:
                        title_map[t_key] = doc_id
        except Exception:
            pass
        return doi_map, title_map

    async def push_sources(self, sources: List[Any], deduplicate: bool = True) -> Dict[str, Any]:
        if not self.is_configured:
            return {
                "ok": False,
                "synced": 0,
                "skipped": 0,
                "created_ids": [],
                "item_ids_by_source_id": {},
                "errors": ["Akun Mendeley Anda belum tersambung. Sambungkan akun Mendeley di Pengaturan Profil terlebih dahulu."],
            }

        try:
            token = await self.ensure_valid_access_token()
        except Exception as exc:
            return {
                "ok": False,
                "synced": 0,
                "skipped": 0,
                "created_ids": [],
                "item_ids_by_source_id": {},
                "errors": [str(exc)],
            }

        synced = 0
        skipped = 0
        created_ids: List[str] = []
        item_ids_by_source_id: Dict[int, str] = {}
        errors: List[str] = []

        async with httpx.AsyncClient(timeout=25.0) as client:
            doi_map: Dict[str, str] = {}
            title_map: Dict[str, str] = {}
            if deduplicate:
                doi_map, title_map = await self._fetch_existing_index(client, token)

            for src in sources:
                src_id = getattr(src, "id", None) if not isinstance(src, dict) else src.get("id")
                payload = self.build_mendeley_document(src)
                idents = payload.get("identifiers") if isinstance(payload.get("identifiers"), dict) else {}
                d_key = _normalize_doi(str(idents.get("doi") or ""))
                t_key = _normalize_title_key(str(payload.get("title") or ""))

                if deduplicate:
                    existing_id = (d_key and doi_map.get(d_key)) or (t_key and title_map.get(t_key)) or ""
                    if existing_id:
                        skipped += 1
                        if src_id is not None:
                            item_ids_by_source_id[int(src_id)] = existing_id
                        continue

                try:
                    res = await client.post(
                        MENDELEY_DOCUMENTS_URL,
                        headers=self._headers(token),
                        json=payload,
                    )
                    if res.status_code == 401 and self.refresh_token:
                        token = await self.ensure_valid_access_token(force_refresh=True)
                        res = await client.post(
                            MENDELEY_DOCUMENTS_URL,
                            headers=self._headers(token),
                            json=payload,
                        )
                    if res.status_code in (200, 201):
                        data = res.json() if res.content else {}
                        doc_id = str(data.get("id") or "").strip()
                        synced += 1
                        if doc_id:
                            created_ids.append(doc_id)
                            if src_id is not None:
                                item_ids_by_source_id[int(src_id)] = doc_id
                            if d_key:
                                doi_map[d_key] = doc_id
                            if t_key:
                                title_map[t_key] = doc_id
                    else:
                        errors.append(f"HTTP {res.status_code}: {res.text[:180]}")
                except Exception as exc:
                    errors.append(str(exc))

        return {
            "ok": len(errors) == 0 and (synced > 0 or skipped > 0 or len(sources) == 0),
            "synced": synced,
            "skipped": skipped,
            "created_ids": created_ids,
            "item_ids_by_source_id": item_ids_by_source_id,
            "errors": errors,
        }


def build_mendeley_client_for_user(user: Any, db: Any = None) -> MendeleyWebClient:
    """Buat MendeleyWebClient khusus milik user yang login (tidak pernah jatuh ke kredensial global)."""
    if user is None:
        return MendeleyWebClient(profile_id="", access_token="", refresh_token="")
    return MendeleyWebClient(
        profile_id=(getattr(user, "mendeley_profile_id", "") or "").strip(),
        access_token=(getattr(user, "mendeley_access_token", "") or "").strip(),
        refresh_token=(getattr(user, "mendeley_refresh_token", "") or "").strip(),
        token_expires_at=getattr(user, "mendeley_token_expires_at", None),
        user=user,
        db=db,
    )


def persist_mendeley_ids_for_user(
    db: Any,
    sources: List[Any],
    mendeley_profile_id: str,
    item_ids_by_source_id: Dict[int, str],
) -> int:
    """Simpan UUID dokumen Mendeley per-user ke Source.raw['mendeley_by_user'][profile_id] tanpa menimpa Zotero."""
    pid = str(mendeley_profile_id or "").strip()
    if db is None or not pid or not item_ids_by_source_id:
        return 0

    updated = 0
    for src in sources:
        sid = getattr(src, "id", None)
        if sid is None:
            continue
        doc_uuid = str(item_ids_by_source_id.get(int(sid)) or "").strip()
        if not doc_uuid:
            continue
        raw_cur = dict(getattr(src, "raw", None) or {})
        by_user = dict(raw_cur.get("mendeley_by_user") or {})
        by_user[pid] = {
            "document_id": doc_uuid,
            "uuid": doc_uuid,
            "profile_id": pid,
        }
        raw_cur["mendeley_by_user"] = by_user
        src.raw = raw_cur
        updated += 1

    if updated > 0:
        try:
            db.commit()
        except Exception:
            db.rollback()
    return updated
