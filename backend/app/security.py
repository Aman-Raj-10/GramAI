from __future__ import annotations

import logging
import re
from typing import Any, Optional

from fastapi import HTTPException, Request

from app.services.exotel_service import get_exotel_service

logger = logging.getLogger(__name__)

_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}
_PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip", "ngrok-trace-id")

_PATH_TOKEN_RE = re.compile(r"(/api/exotel/ws/voicebot/)[^?\s\"']+")
_QS_TOKEN_RE = re.compile(r"([?&](?:token|x-exotel-token|x-gramai-token|api_key|key)=)[^&\s\"']+", re.IGNORECASE)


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
