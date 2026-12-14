import base64
import hashlib
import hmac
import re
import secrets
import time
import urllib.parse
import httpx
from datetime import datetime
from typing import Dict, Any, List, Optional
from backend.app.config import settings

ZOTERO_ALLOWED_FIELDS: Dict[str, set] = {
    "journalArticle": {
        "itemType", "title", "creators", "abstractNote", "publicationTitle",
        "volume", "issue", "pages", "date", "DOI", "ISSN", "url",
        "accessDate", "language", "extra", "collections", "tags",
    },
    "book": {
        "itemType", "title", "creators", "abstractNote", "publisher",
        "place", "date", "numPages", "ISBN", "url", "accessDate",
        "language", "extra", "collections", "tags",
    },
    "bookSection": {
        "itemType", "title", "creators", "abstractNote", "bookTitle",
        "publisher", "place", "pages", "date", "ISBN", "url",
        "accessDate", "language", "extra", "collections", "tags",
    },
    "conferencePaper": {
        "itemType", "title", "creators", "abstractNote", "proceedingsTitle",
        "publisher", "place", "pages", "date", "DOI", "url",
        "accessDate", "language", "extra", "collections", "tags",
    },
    "thesis": {
        "itemType", "title", "creators", "abstractNote", "thesisType",
        "university", "place", "date", "numPages", "url",
        "accessDate", "language", "extra", "collections", "tags",
    },
    "report": {
        "itemType", "title", "creators", "abstractNote", "reportType",
        "institution", "place", "pages", "date", "url",
        "accessDate", "language", "extra", "collections", "tags",
    },
    "newspaperArticle": {
        "itemType", "title", "creators", "abstractNote", "publicationTitle",
        "place", "edition", "date", "section", "pages", "ISSN", "url",
        "accessDate", "language", "extra", "collections", "tags",
    },
    "webpage": {
        "itemType", "title", "creators", "abstractNote", "websiteTitle",
        "date", "url", "accessDate", "language", "extra", "collections", "tags",
    },
    "case": {
        "itemType", "caseName", "creators", "abstractNote", "court", "docketNumber",
        "dateDecided", "reporter", "reporterVolume", "firstPage", "history",
        "url", "accessDate", "language", "extra", "collections", "tags",
    },
    "statute": {
        "itemType", "nameOfAct", "creators", "abstractNote", "code", "codeNumber",
        "publicLawNumber", "dateEnacted", "pages", "section", "session", "history",
        "url", "accessDate", "language", "extra", "collections", "tags",
    },
}


class ZoteroWebClient:
    def __init__(
        self,
        user_id: Optional[str] = None,
        api_key: Optional[str] = None,
        collection_key: Optional[str] = None,
    ):
        self.user_id = (user_id if user_id is not None else getattr(settings, "zotero_user_id", "")).strip()
        self.api_key = (api_key if api_key is not None else getattr(settings, "zotero_api_key", "")).strip()
        self.collection_key = (
            collection_key if collection_key is not None else getattr(settings, "zotero_collection_key", "")
        ).strip()
        self.base_url = f"https://api.zotero.org/users/{self.user_id}/items" if self.user_id else None

    @property
    def is_configured(self) -> bool:
        return bool(self.user_id and self.api_key and self.base_url)

    def _headers(self) -> Dict[str, str]:
        return {
            "Zotero-API-Key": self.api_key,
            "Zotero-API-Version": "3",
            "Content-Type": "application/json",
        }

    async def verify_credentials(self) -> Dict[str, Any]:
        if not self.is_configured:
            return {"valid": False, "error": "ZOTERO_USER_ID atau ZOTERO_API_KEY belum diisi di .env"}
        url = f"https://api.zotero.org/keys/{self.api_key}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                res = await client.get(url, headers={"Zotero-API-Version": "3"})
                if res.status_code != 200:
                    return {"valid": False, "status_code": res.status_code, "error": res.text}
                info = res.json()
                key_user_id = str(info.get("userID", ""))
                access = info.get("access", {}).get("user", {})
                if key_user_id and key_user_id != str(self.user_id):
                    return {
                        "valid": False,
                        "error": f"User ID tidak cocok (API key milik userID {key_user_id}, .env berisi {self.user_id})",
                    }
                return {
                    "valid": True,
                    "user_id": key_user_id or self.user_id,
                    "username": info.get("username"),
                    "write_access": bool(access.get("write", False)),
                }
            except Exception as e:
                return {"valid": False, "error": str(e)}

    def build_zotero_item(self, source: Any) -> Dict[str, Any]:
        src_dict = source if isinstance(source, dict) else getattr(source, "__dict__", {})

        def get_val(key, default=None):
            val = src_dict.get(key, default) if isinstance(src_dict, dict) else getattr(src_dict, key, default)
            return default if val is None else val

        stype = str(get_val("type", "journal-article")).lower()
        mapping = {
            "journal-article": "journalArticle",
            "journalarticle": "journalArticle",
            "article": "journalArticle",
            "book": "book",
            "monograph": "book",
            "book-chapter": "bookSection",
            "booksection": "bookSection",
            "thesis": "thesis",
            "dissertation": "thesis",
            "proceedings": "conferencePaper",
            "proceedings-article": "conferencePaper",
            "conferencepaper": "conferencePaper",
            "report": "report",
            "web": "webpage",
            "webpage": "webpage",
            "statute": "statute",
            "legislation": "statute",
            "regulation": "statute",
            "court-decision": "case",
            "case": "case",
            "newspaper": "newspaperArticle",
            "newspaperarticle": "newspaperArticle",
            "newspaper-article": "newspaperArticle",
            "interview": "newspaperArticle",
            "wawancara": "newspaperArticle",
        }
        item_type = mapping.get(stype, "journalArticle")

        authors = get_val("authors", []) or []
        creators = []
        for a in authors:
            if isinstance(a, dict):
                given = (a.get("given") or "").strip()
                family = (a.get("family") or "").strip()
                single_name = (a.get("name") or "").strip()
            else:
                given = (getattr(a, "given", "") or "").strip()
                family = (getattr(a, "family", "") or "").strip()
                single_name = (getattr(a, "name", "") or "").strip()

            if given and family:
                creators.append({"creatorType": "author", "firstName": given, "lastName": family})
            elif family:
                creators.append({"creatorType": "author", "name": family})
            elif given:
                creators.append({"creatorType": "author", "name": given})
            elif single_name:
                creators.append({"creatorType": "author", "name": single_name})

        if not creators:
            creators.append({"creatorType": "author", "name": "Unknown Author"})

        year_val = get_val("year", "")
        year_str = str(year_val).strip() if year_val not in (None, "", "None") else ""
        doi_val = str(get_val("doi", "")).strip().replace("https://doi.org/", "")
        url_val = str(get_val("url", "")).strip() or (f"https://doi.org/{doi_val}" if doi_val else "")
        venue_val = str(get_val("venue", "")).strip()
        publisher_val = str(get_val("publisher", "")).strip()
        city_val = str(get_val("city", "")).strip()
        origin_db = str(get_val("origin_db", "")).strip()
        pages_val = str(get_val("pages", "")).strip()
        abstract_val = str(get_val("abstract", "")).strip()
        flags_val = get_val("flags", {}) or {}
        if not isinstance(flags_val, dict):
            flags_val = {}
        isbn_val = str(get_val("isbn", "") or flags_val.get("isbn") or "").strip()
        issn_val = str(get_val("issn", "") or flags_val.get("issn") or "").strip()

        # Jika city kosong tapi publisher berpola "Jakarta: Rajawali Pers", pisahkan otomatis
        if not city_val and ":" in publisher_val:
            maybe_city, maybe_pub = [p.strip() for p in publisher_val.split(":", 1)]
            if maybe_city and maybe_pub and len(maybe_city) <= 40:
                city_val, publisher_val = maybe_city, maybe_pub

        if not city_val and flags_val.get("publish_place"):
            city_val = str(flags_val.get("publish_place")).strip()

        # Ekstrak ISBN dari flags atau teks abstract
        isbn_val = str(flags_val.get("isbn") or "").strip()
        if not isbn_val and abstract_val:
            m_isbn = re.search(r"ISBN[:\s]+([0-9Xx-]{10,17})", abstract_val)
            if m_isbn:
                isbn_val = m_isbn.group(1).strip()

        # Ekstrak jumlah halaman numerik untuk Zotero book (numPages)
        num_pages_val = ""
        if pages_val:
            m_pg = re.search(r"(\d+)", pages_val)
            if m_pg:
                num_pages_val = m_pg.group(1)

        extra_parts = []
        if doi_val and item_type not in ("journalArticle", "conferencePaper"):
            extra_parts.append(f"DOI: {doi_val}")
        if origin_db:
            extra_parts.append(f"Source DB: {origin_db}")

        clean_title_val = str(get_val("title", "Tanpa Judul")).strip() or "Tanpa Judul"
        code_num_val = str(flags_val.get("code_number") or clean_title_val).strip()
        raw_item: Dict[str, Any] = {
            "itemType": item_type,
            "title": clean_title_val,
            "nameOfAct": clean_title_val,
            "caseName": clean_title_val,
            "court": venue_val,
            "docketNumber": code_num_val,
            "dateDecided": year_str,
            "code": venue_val or "Lembaran Negara Republik Indonesia",
            "codeNumber": code_num_val,
            "dateEnacted": year_str,
            "creators": creators,
            "date": str(flags_val.get("interview_date_display") or year_str).strip(),
            "section": str(flags_val.get("interview_time") or "").strip(),
            "publicationTitle": venue_val,
            "bookTitle": venue_val,
            "proceedingsTitle": venue_val,
            "websiteTitle": venue_val,
            "volume": str(get_val("volume", "")).strip(),
            "issue": str(get_val("issue", "")).strip(),
            "pages": pages_val,
            "numPages": num_pages_val,
            "ISBN": isbn_val,
            "publisher": publisher_val,
            "institution": publisher_val,
            "university": publisher_val,
            "place": city_val,
            "DOI": doi_val,
            "url": url_val,
            "accessDate": datetime.utcnow().strftime("%Y-%m-%d"),
            "abstractNote": str(get_val("abstract", "")).strip(),
            "language": str(get_val("language", "")).strip(),
            "extra": " | ".join(extra_parts),
            "tags": [{"tag": "SkripsiKu"}],
        }

        if self.collection_key:
            raw_item["collections"] = [self.collection_key]

        allowed = ZOTERO_ALLOWED_FIELDS.get(item_type, ZOTERO_ALLOWED_FIELDS["journalArticle"])
        cleaned = {
            k: v for k, v in raw_item.items()
            if k in allowed and v not in (None, "", "None")
        }
        cleaned["creators"] = creators
        final_isbn = str(get_val("isbn", "") or flags_val.get("isbn") or "").strip()
        final_issn = str(get_val("issn", "") or flags_val.get("issn") or "").strip()
        if final_isbn and "ISBN" in allowed:
            cleaned["ISBN"] = final_isbn
        if final_issn and "ISSN" in allowed:
            cleaned["ISSN"] = final_issn

        final_isbn = str(get_val("isbn", "") or flags_val.get("isbn") or "").strip()
        final_issn = str(get_val("issn", "") or flags_val.get("issn") or "").strip()
        if final_isbn and "ISBN" in allowed:
            cleaned["ISBN"] = final_isbn
        if final_issn and "ISSN" in allowed:
            cleaned["ISSN"] = final_issn

        return cleaned

    async def _find_existing_key_in_zotero(self, client: httpx.AsyncClient, item: Dict[str, Any]) -> Optional[str]:
        title_or_act = item.get("title") or item.get("nameOfAct") or ""
        query = item.get("DOI") or title_or_act[:80]
        if not query:
            return None
        try:
            res = await client.get(self.base_url, params={"q": query, "limit": 10}, headers=self._headers())
            if res.status_code != 200:
                return None
            target_doi = (item.get("DOI") or "").strip().lower()
            target_title = (item.get("title") or item.get("nameOfAct") or "").strip().lower()
            for ex in res.json():
                data = ex.get("data", {})
                ex_doi = (data.get("DOI") or "").strip().lower()
                ex_title = (data.get("title") or data.get("nameOfAct") or "").strip().lower()
                if (target_doi and ex_doi == target_doi) or (target_title and ex_title == target_title):
                    found_key = str(ex.get("key") or data.get("key") or "").strip()
                    return found_key or "__exists__"
        except Exception:
            return None
        return None

    async def _exists_in_zotero(self, client: httpx.AsyncClient, item: Dict[str, Any]) -> bool:
        return bool(await self._find_existing_key_in_zotero(client, item))

    async def push_sources(self, sources: List[Any], deduplicate: bool = True) -> Dict[str, Any]:
        if not self.is_configured:
            return {
                "ok": False,
                "synced": 0,
                "skipped": 0,
                "failed": len(sources),
                "created_keys": [],
                "item_keys_by_source_id": {},
                "item_keys_by_index": {},
                "user_id": "",
                "errors": ["Akun Zotero belum tersambung. Sambungkan akun Zotero Anda melalui menu Pengaturan Profil."],
            }

        if not sources:
            return {
                "ok": True,
                "synced": 0,
                "skipped": 0,
                "failed": 0,
                "created_keys": [],
                "item_keys_by_source_id": {},
                "item_keys_by_index": {},
                "user_id": self.user_id,
                "errors": [],
            }

        synced = skipped = failed = 0
        created_keys: List[str] = []
        item_keys_by_source_id: Dict[int, str] = {}
        item_keys_by_index: Dict[int, str] = {}
        errors: List[str] = []

        def _extract_src_id(s: Any) -> Optional[int]:
            sid = s.get("id") if isinstance(s, dict) else getattr(s, "id", None)
            try:
                return int(sid) if sid is not None else None
            except Exception:
                return None

        async with httpx.AsyncClient(timeout=20.0) as client:
            items_to_create: List[Dict[str, Any]] = []
            items_meta: List[tuple[int, Optional[int]]] = []
            pdf_urls_for_items: List[str] = []
            for src_idx, src in enumerate(sources):
                src_id = _extract_src_id(src)
                z_item = self.build_zotero_item(src)
                if deduplicate:
                    existing_key = await self._find_existing_key_in_zotero(client, z_item)
                    if existing_key:
                        skipped += 1
                        if existing_key != "__exists__":
                            item_keys_by_index[src_idx] = existing_key
                            if src_id is not None:
                                item_keys_by_source_id[src_id] = existing_key
                        continue
                items_to_create.append(z_item)
                items_meta.append((src_idx, src_id))
                src_d = src if isinstance(src, dict) else getattr(src, "__dict__", {})
                oa_u = str((src_d.get("oa_url") if isinstance(src_d, dict) else getattr(src_d, "oa_url", "")) or "").strip()
                if not oa_u and z_item.get("url", "").lower().endswith(".pdf"):
                    oa_u = z_item["url"]
                pdf_urls_for_items.append(oa_u)

            attachment_items: List[Dict[str, Any]] = []
            for i in range(0, len(items_to_create), 50):
                batch = items_to_create[i : i + 50]
                batch_meta = items_meta[i : i + 50]
                batch_pdfs = pdf_urls_for_items[i : i + 50]
                try:
                    res = await client.post(self.base_url, json=batch, headers=self._headers())
                    if res.status_code in (200, 201):
                        resp_data = res.json() if res.text else {}
                        successful = resp_data.get("successful", {})
                        unchanged = resp_data.get("unchanged", {})
                        failed_map = resp_data.get("failed", {})

                        if isinstance(successful, dict) and successful:
                            synced += len(successful)
                            for idx_str, entry in successful.items():
                                if isinstance(entry, dict) and entry.get("key"):
                                    pkey = str(entry["key"]).strip()
                                    created_keys.append(pkey)
                                    idx_num = int(idx_str) if str(idx_str).isdigit() else -1
                                    if 0 <= idx_num < len(batch_meta):
                                        orig_idx, orig_sid = batch_meta[idx_num]
                                        item_keys_by_index[orig_idx] = pkey
                                        if orig_sid is not None:
                                            item_keys_by_source_id[orig_sid] = pkey
                                    if 0 <= idx_num < len(batch_pdfs) and batch_pdfs[idx_num]:
                                        attachment_items.append({
                                            "itemType": "attachment",
                                            "parentItem": pkey,
                                            "linkMode": "linked_url",
                                            "title": "Full Text PDF",
                                            "url": batch_pdfs[idx_num],
                                            "contentType": "application/pdf",
                                        })
                        elif not failed_map:
                            synced += len(batch)

                        if isinstance(unchanged, dict):
                            skipped += len(unchanged)
                            for idx_str, u_key in unchanged.items():
                                pkey = str(u_key.get("key") if isinstance(u_key, dict) else u_key or "").strip()
                                idx_num = int(idx_str) if str(idx_str).isdigit() else -1
                                if pkey and 0 <= idx_num < len(batch_meta):
                                    orig_idx, orig_sid = batch_meta[idx_num]
                                    item_keys_by_index[orig_idx] = pkey
                                    if orig_sid is not None:
                                        item_keys_by_source_id[orig_sid] = pkey

                        if isinstance(failed_map, dict) and failed_map:
                            failed += len(failed_map)
                            for idx_str, err_obj in failed_map.items():
                                msg = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)
                                errors.append(f"Item #{idx_str}: {msg}")
                    else:
                        failed += len(batch)
                        errors.append(f"HTTP {res.status_code}: {res.text[:300]}")
                except Exception as e:
                    failed += len(batch)
                    errors.append(f"Koneksi Zotero Web API gagal: {str(e)}")

            for j in range(0, len(attachment_items), 50):
                try:
                    await client.post(self.base_url, json=attachment_items[j : j + 50], headers=self._headers())
                except Exception:
                    pass

        return {
            "ok": failed == 0 and (synced > 0 or skipped > 0),
            "synced": synced,
            "skipped": skipped,
            "failed": failed,
            "created_keys": created_keys,
            "item_keys_by_source_id": item_keys_by_source_id,
            "item_keys_by_index": item_keys_by_index,
            "user_id": self.user_id,
            "errors": errors,
        }

    async def push_source(self, source: Any) -> bool:
        result = await self.push_sources([source], deduplicate=False)
        return result["ok"] and result["synced"] > 0


# ==============================================================================
# Helper Per-User & OAuth 1.0a Zotero (RFC 5849 HMAC-SHA1)
# ==============================================================================
ZOTERO_OAUTH_REQUEST_URL = "https://www.zotero.org/oauth/request"
ZOTERO_OAUTH_AUTHORIZE_URL = "https://www.zotero.org/oauth/authorize"
ZOTERO_OAUTH_ACCESS_URL = "https://www.zotero.org/oauth/access"


def is_zotero_oauth_configured() -> bool:
    return bool(
        (getattr(settings, "zotero_oauth_client_key", "") or "").strip()
        and (getattr(settings, "zotero_oauth_client_secret", "") or "").strip()
    )


def build_zotero_client_for_user(user: Any) -> ZoteroWebClient:
    """Bangun ZoteroWebClient milik user yang sedang login tanpa fallback ke .env admin pada mode multi-user."""
    if user is not None:
        uid = (getattr(user, "zotero_user_id", None) or "").strip()
        key = (getattr(user, "zotero_api_key", None) or "").strip()
        col = (getattr(user, "zotero_collection_key", None) or "").strip()
        if uid and key:
            return ZoteroWebClient(user_id=uid, api_key=key, collection_key=col)
        return ZoteroWebClient(user_id="", api_key="", collection_key="")

    from backend.app.auth.supabase_auth import is_supabase_auth_enabled

    if is_supabase_auth_enabled():
        return ZoteroWebClient(user_id="", api_key="", collection_key="")
    return ZoteroWebClient()


def persist_zotero_keys_for_user(
    db: Any,
    sources: List[Any],
    zotero_user_id: str,
    item_keys_by_source_id: Dict[int, str],
) -> int:
    """Simpan pemetaan item_key Zotero per-user pada Source.raw['zotero_by_user'] agar tidak saling menimpa."""
    uid = (zotero_user_id or "").strip()
    if not uid or not item_keys_by_source_id or not sources:
        return 0
    from sqlalchemy.orm.attributes import flag_modified

    updated = 0
    for src in sources:
        sid = getattr(src, "id", None)
        if sid is None:
            continue
        key = (item_keys_by_source_id.get(int(sid)) or "").strip()
        if not key:
            continue
        raw_cur = dict(src.raw or {})
        by_user = dict(raw_cur.get("zotero_by_user") or {})
        by_user[uid] = {
            "zotero_item_key": key,
            "key": key,
            "user_id": uid,
        }
        raw_cur["zotero_by_user"] = by_user
        src.raw = raw_cur
        flag_modified(src, "raw")
        updated += 1
    if updated and db is not None:
        db.commit()
    return updated


def _oauth_percent_encode(val: Any) -> str:
    return urllib.parse.quote(str(val), safe="~")


def _oauth1_authorization_header(
    method: str,
    url: str,
    consumer_key: str,
    consumer_secret: str,
    token: str = "",
    token_secret: str = "",
    extra_params: Optional[Dict[str, str]] = None,
) -> str:
    oauth_params: Dict[str, str] = {
        "oauth_consumer_key": consumer_key,
        "oauth_nonce": secrets.token_hex(16),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_version": "1.0",
    }
    if token:
        oauth_params["oauth_token"] = token
    if extra_params:
        for k, v in extra_params.items():
            oauth_params[str(k)] = str(v)

    parsed = urllib.parse.urlsplit(url)
    base_url = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{parsed.path}"
    query_pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)

    all_pairs = [(k, v) for k, v in query_pairs] + [(k, v) for k, v in oauth_params.items()]
    encoded_pairs = sorted(
        (_oauth_percent_encode(k), _oauth_percent_encode(v)) for k, v in all_pairs
    )
    param_str = "&".join(f"{k}={v}" for k, v in encoded_pairs)
    base_str = "&".join(
        [
            method.upper(),
            _oauth_percent_encode(base_url),
            _oauth_percent_encode(param_str),
        ]
    )
    signing_key = f"{_oauth_percent_encode(consumer_secret)}&{_oauth_percent_encode(token_secret)}"
    digest = hmac.new(signing_key.encode("utf-8"), base_str.encode("utf-8"), hashlib.sha1).digest()
    oauth_params["oauth_signature"] = base64.b64encode(digest).decode("ascii")

    header_parts = [
        f'{_oauth_percent_encode(k)}="{_oauth_percent_encode(v)}"'
        for k, v in sorted(oauth_params.items())
    ]
    return "OAuth " + ", ".join(header_parts)


async def zotero_oauth_request_token(callback_url: str, app_name: str = "Lazy Student Tools") -> Dict[str, str]:
    ck = (getattr(settings, "zotero_oauth_client_key", "") or "").strip()
    cs = (getattr(settings, "zotero_oauth_client_secret", "") or "").strip()
    if not ck or not cs:
        raise ValueError("Zotero OAuth belum dikonfigurasi oleh admin (ZOTERO_OAUTH_CLIENT_KEY / SECRET kosong).")

    auth_header = _oauth1_authorization_header(
        method="POST",
        url=ZOTERO_OAUTH_REQUEST_URL,
        consumer_key=ck,
        consumer_secret=cs,
        extra_params={"oauth_callback": callback_url},
    )
    async with httpx.AsyncClient(timeout=20.0) as client:
        res = await client.post(
            ZOTERO_OAUTH_REQUEST_URL,
            headers={"Authorization": auth_header},
        )
    if res.status_code != 200:
        raise RuntimeError(f"Zotero request token gagal (HTTP {res.status_code}).")

    parsed = dict(urllib.parse.parse_qsl(res.text.strip()))
    req_token = (parsed.get("oauth_token") or "").strip()
    req_secret = (parsed.get("oauth_token_secret") or "").strip()
    if not req_token or not req_secret:
        raise RuntimeError("Respons token sementara Zotero tidak lengkap.")

    qs = urllib.parse.urlencode(
        {
            "oauth_token": req_token,
            "name": app_name,
            "library_access": "1",
            "notes_access": "0",
            "write_access": "1",
            "all_groups": "none",
        }
    )
    return {
        "oauth_token": req_token,
        "oauth_token_secret": req_secret,
        "authorize_url": f"{ZOTERO_OAUTH_AUTHORIZE_URL}?{qs}",
    }


async def zotero_oauth_exchange_access_token(
    oauth_token: str,
    oauth_token_secret: str,
    oauth_verifier: str,
) -> Dict[str, str]:
    ck = (getattr(settings, "zotero_oauth_client_key", "") or "").strip()
    cs = (getattr(settings, "zotero_oauth_client_secret", "") or "").strip()
    if not ck or not cs:
        raise ValueError("Zotero OAuth belum dikonfigurasi.")

    auth_header = _oauth1_authorization_header(
        method="POST",
        url=ZOTERO_OAUTH_ACCESS_URL,
        consumer_key=ck,
        consumer_secret=cs,
        token=oauth_token,
        token_secret=oauth_token_secret,
        extra_params={"oauth_verifier": oauth_verifier},
    )
    async with httpx.AsyncClient(timeout=20.0) as client:
        res = await client.post(
            ZOTERO_OAUTH_ACCESS_URL,
            headers={"Authorization": auth_header},
        )
    if res.status_code != 200:
        raise RuntimeError(f"Penukaran access token Zotero gagal (HTTP {res.status_code}).")

    parsed = dict(urllib.parse.parse_qsl(res.text.strip()))
    api_key = (parsed.get("oauth_token_secret") or parsed.get("oauth_token") or "").strip()
    zotero_uid = (parsed.get("userID") or "").strip()
    zotero_username = (parsed.get("username") or "").strip()
    if not api_key or not zotero_uid:
        raise RuntimeError("Data userID atau API key dari Zotero OAuth tidak lengkap.")

    return {
        "api_key": api_key,
        "zotero_user_id": zotero_uid,
        "zotero_username": zotero_username,
    }