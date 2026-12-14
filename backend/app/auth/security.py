"""Utilitas keamanan aplikasi: proteksi SSRF, header keamanan HTTP, dan rate limiter."""

from __future__ import annotations

import ipaddress
import os
import socket
import time
import urllib.parse
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

_RATE_BUCKETS: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)

_RATE_RULES = {
    "/api/auth/login": (15, 60.0),
    "/api/auth/register": (15, 60.0),
    "/api/auth/forgot-password": (15, 60.0),
    "/api/auth/zotero/oauth/start": (10, 60.0),
    "/api/auth/mendeley/oauth/start": (10, 60.0),
    "/api/billing/orders": (10, 60.0),
    "/api/billing/orders/with-proof": (10, 60.0),
    "/api/projects/restore": (10, 60.0),
    "/api/tools/library-search": (30, 60.0),
    "/api/tools/export-humanized-docx": (30, 60.0),
}


def validate_safe_public_url(url: str) -> str:
    """Validasi URL agar hanya mengarah ke host publik (mencegah SSRF ke localhost/LAN/metadata)."""
    clean = (url or "").strip()
    if clean.startswith("10.") and "://" not in clean:
        clean = f"https://doi.org/{clean}"

    parsed = urllib.parse.urlparse(clean)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="URL tidak diizinkan (hanya http/https yang diperbolehkan).")

    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise HTTPException(status_code=400, detail="URL tidak valid (hostname kosong).")

    if host in ("localhost", "0.0.0.0") or host.endswith(".local") or host.endswith(".internal"):
        raise HTTPException(status_code=400, detail="URL tidak diizinkan (alamat lokal/privat diblokir).")

    try:
        ip_obj = ipaddress.ip_address(host)
        ips = [ip_obj]
    except ValueError:
        try:
            addr_info = socket.getaddrinfo(host, None)
            ips = []
            for info in addr_info:
                raw_ip = info[4][0].split("%")[0]
                ips.append(ipaddress.ip_address(raw_ip))
        except socket.gaierror:
            ips = []

    for ip_obj in ips:
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise HTTPException(status_code=400, detail="URL tidak diizinkan (alamat lokal/privat diblokir).")

    return clean


def _extract_client_ip(request: Request) -> str:
    peer_ip = request.client.host if request.client else "unknown"
    if peer_ip in ("127.0.0.1", "::1"):
        cf_ip = (request.headers.get("CF-Connecting-IP") or "").strip()
        if cf_ip:
            return cf_ip
        fwd = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
        if fwd:
            return fwd
    return peer_ip


class SecurityHeadersAndRateLimitMiddleware(BaseHTTPMiddleware):
    """Sisipkan header keamanan standar & batasi request endpoint sensitif per IP."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        in_pytest = bool(os.environ.get("PYTEST_CURRENT_TEST"))
        force_rl = os.environ.get("ENABLE_RATE_LIMIT_IN_TESTS") == "1"

        if (not in_pytest or force_rl) and path in _RATE_RULES:
            max_req, window_sec = _RATE_RULES[path]
            client_ip = _extract_client_ip(request)
            bucket = _RATE_BUCKETS[(client_ip, path)]
            now = time.monotonic()
            while bucket and (now - bucket[0]) > window_sec:
                bucket.popleft()
            if len(_RATE_BUCKETS) > 1024:
                stale_keys = [
                    k for k, dq in _RATE_BUCKETS.items()
                    if not dq or (now - dq[-1]) > _RATE_RULES.get(k[1], (0, 60.0))[1]
                ]
                for k in stale_keys:
                    _RATE_BUCKETS.pop(k, None)
            if len(bucket) >= max_req:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Terlalu banyak permintaan. Coba lagi dalam beberapa saat."},
                )
            bucket.append(now)

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob: https:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com data:; script-src 'self' 'unsafe-inline'; connect-src 'self' https:; frame-ancestors 'none'; base-uri 'self'",
        )
        return response
