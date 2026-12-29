from __future__ import annotations

import logging
import re
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, Optional, Tuple

from fastapi import HTTPException, Request

from app.config import get_settings
from app.services.exotel_service import get_exotel_service

logger = logging.getLogger(__name__)

_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}
_PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip", "ngrok-trace-id")

_PATH_TOKEN_RE = re.compile(r"(/api/exotel/ws/voicebot/)[^?\s\"']+")
_QS_TOKEN_RE = re.compile(r"([?&](?:token|x-exotel-token|x-gramai-token|api_key|key)=)[^&\s\"']+", re.IGNORECASE)

_SCHEME_DETAIL_RE = re.compile(r"^/api/schemes/[a-zA-Z0-9_-]+$")
_CALL_SESSION_RE = re.compile(r"^/api/call/[a-zA-Z0-9_-]+$")

# Explicit allowlist of public HTTP routes when TUNNEL_ONLY_WS=false (cloud deployment mode).
# Privileged endpoints (/api/exotel/outbound) and direct paid-provider endpoints
# (/api/voice/asr, /api/voice/tts, /api/voice/sarvam/stt, /api/voice/sarvam/tts, /api/voice/translate)
# as well as /docs, /redoc, /openapi.json are intentionally EXCLUDED.
_PUBLIC_CLOUD_ROUTES: Dict[str, Tuple[str, ...]] = {
    "/": ("GET", "HEAD"),
    "/api/health": ("GET", "HEAD"),
    "/api/schemes": ("GET",),
    "/api/search": ("POST",),
    "/api/eligibility": ("POST",),
    "/api/voice/status": ("GET",),
    "/api/voice/sarvam/status": ("GET",),
    "/api/exotel/status": ("GET",),
    "/api/exotel/passthru": ("GET", "POST"),
    "/api/exotel/gather": ("GET", "POST"),
}

_PUBLIC_DEMO_CALL_ROUTES: Dict[str, Tuple[str, ...]] = {
    "/api/call/start": ("POST",),
    "/api/call/turn": ("POST",),
    "/api/call/profile": ("POST",),
}


def is_public_cloud_route(method: str, path: str, *, allow_demo_calls: bool = False) -> bool:
    """
    Returns True ONLY for explicitly allowlisted public HTTP routes in cloud deployment mode.
    OPTIONS preflight is permitted only for paths that exist in the allowlist.
    """
    m = method.upper()
    norm_path = path if path == "/" else path.rstrip("/")

    allowed_methods = _PUBLIC_CLOUD_ROUTES.get(norm_path)
    if allowed_methods and (m in allowed_methods or m == "OPTIONS"):
        return True

    if _SCHEME_DETAIL_RE.match(norm_path) and m in ("GET", "OPTIONS"):
        return True

    if allow_demo_calls:
        demo_methods = _PUBLIC_DEMO_CALL_ROUTES.get(norm_path)
        if demo_methods and (m in demo_methods or m == "OPTIONS"):
            return True
        if _CALL_SESSION_RE.match(norm_path) and m in ("GET", "OPTIONS"):
            return True

    return False


def get_client_ip(request: Request) -> str:
    """Extracts the caller IP address for rate limiting (never used for authentication)."""
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        first = xff.split(",")[0].strip()
        if first:
            return first
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else "unknown"


class SlidingWindowRateLimiter:
    """Lightweight in-memory per-IP sliding-window rate limiter with bounded cleanup."""

    def __init__(self, max_buckets: int = 5000) -> None:
        self._lock = threading.Lock()
        self._hits: Dict[Tuple[str, str], Deque[float]] = {}
        self._max_buckets = max_buckets

    def check(self, bucket: str, key: str, limit: int, window_seconds: int) -> bool:
        if limit <= 0 or window_seconds <= 0:
            return True
        now = time.monotonic()
        cutoff = now - window_seconds
        map_key = (bucket, key)
        with self._lock:
            if len(self._hits) > self._max_buckets:
                expired_keys = [k for k, dq in self._hits.items() if not dq or dq[-1] <= cutoff]
                for k in expired_keys:
                    self._hits.pop(k, None)
            dq = self._hits.get(map_key)
            if dq is None:
                dq = deque()
                self._hits[map_key] = dq
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                return False
            dq.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def redact_sensitive_url(value: str) -> str:
    """Redacts webhook tokens from both URL paths and query strings."""
    if not value:
        return value
    cleaned = _PATH_TOKEN_RE.sub(r"\1[REDACTED]", value)
    cleaned = _QS_TOKEN_RE.sub(r"\1[REDACTED]", cleaned)
    return cleaned


class RedactSecretsFilter(logging.Filter):
    """Logging filter that strips secrets/tokens from uvicorn access & error logs."""

    @staticmethod
    def _scrub_arg(arg: Any) -> Any:
        if isinstance(arg, str):
            return redact_sensitive_url(arg)
        return arg

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_url(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(self._scrub_arg(a) for a in record.args)
            elif isinstance(record.args, dict):
                record.args = {k: self._scrub_arg(v) for k, v in record.args.items()}
        return True


def install_log_redaction() -> None:
    """Attaches RedactSecretsFilter idempotently to uvicorn and app loggers."""
    filt = RedactSecretsFilter()
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error", "app"):
        target = logging.getLogger(name)
        if not any(isinstance(f, RedactSecretsFilter) for f in target.filters):
            target.addFilter(filt)
        for handler in target.handlers:
            if not any(isinstance(f, RedactSecretsFilter) for f in handler.filters):
                handler.addFilter(filt)


def extract_request_token(request: Request) -> Optional[str]:
    return (
        request.query_params.get("token")
        or request.headers.get("x-exotel-token")
        or request.headers.get("x-gramai-token")
    )


def is_direct_local_request(request: Request) -> bool:
    """
    Returns True ONLY for direct loopback requests that did NOT arrive through a
    reverse proxy / public tunnel (such as ngrok, which adds X-Forwarded-For /
    X-Forwarded-Host headers even when connecting locally to 127.0.0.1:8000).
    """
    for hdr in _PROXY_HEADERS:
        if request.headers.get(hdr):
            return False
    host = request.client.host if request.client else ""
    return host in _LOOPBACK_HOSTS


def require_webhook_token(request: Request) -> None:
    """
    Requires a valid EXOTEL_WEBHOOK_TOKEN on public Exotel HTTP webhooks
    (/api/exotel/passthru, /api/exotel/gather) whenever the token is configured.
    Never logs or returns the token value.
    """
    exotel_svc = get_exotel_service()
    provided = extract_request_token(request)
    if not exotel_svc.verify_webhook_token(provided):
        logger.warning("Rejected unauthorized Exotel webhook request path=%s", request.url.path)
        raise HTTPException(status_code=401, detail="Unauthorized webhook token")


def require_local_or_token(request: Request) -> None:
    """
    Protects paid/sensitive endpoints (outbound calling, Gemini call sessions,
    Sarvam/BHASHINI STT & TTS) from unauthorized public internet access via ngrok,
    while preserving seamless zero-config local browser simulator usage on localhost.
    """
    if is_direct_local_request(request):
        return

    exotel_svc = get_exotel_service()
    if not exotel_svc.settings.exotel_webhook_token.strip():
        logger.warning(
            "Blocked remote request to %s because EXOTEL_WEBHOOK_TOKEN is not set",
            request.url.path,
        )
        raise HTTPException(
            status_code=403,
            detail="Remote access blocked: configure EXOTEL_WEBHOOK_TOKEN or use localhost.",
        )

    provided = extract_request_token(request)
    if not exotel_svc.verify_webhook_token(provided):
        logger.warning("Rejected unauthorized remote request path=%s", request.url.path)
        raise HTTPException(status_code=403, detail="Forbidden: valid authentication token required for remote access")


def require_demo_call_or_token(request: Request) -> None:
    """
    Guards /api/call/* simulator endpoints:
    - Direct local loopback requests are always allowed (zero-config local simulator).
    - In cloud mode with ALLOW_PUBLIC_DEMO_CALLS=true, requests are allowed subject to
      strict per-IP server-side rate limits (CORS / Origin headers are NOT treated as auth).
    - Otherwise falls back to require_local_or_token (returns 403 for unauthenticated remote requests).
    """
    if is_direct_local_request(request):
        return

    settings = get_settings()
    if settings.allow_public_demo_calls and not settings.tunnel_only_ws:
        ip = get_client_ip(request)
        window = settings.rate_limit_window_seconds
        path = request.url.path.rstrip("/")
        if path == "/api/call/start":
            if not rate_limiter.check("call_start", ip, settings.rate_limit_call_starts, window):
                logger.warning("Rate limit exceeded on /api/call/start ip=%s", ip)
                raise HTTPException(status_code=429, detail="Too many new call sessions. Please wait and try again.")
        if not rate_limiter.check("demo_call", ip, settings.rate_limit_demo_calls, window):
            logger.warning("Rate limit exceeded on %s ip=%s", path, ip)
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Please slow down and try again.")
        return

    require_local_or_token(request)
