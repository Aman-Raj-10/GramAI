from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.routers import call, exotel, schemes, voice
from app.security import (
    get_client_ip,
    install_log_redaction,
    is_direct_local_request,
    is_public_cloud_route,
    rate_limiter,
)
from app.services.exotel_service import get_exotel_service
from app.services.gemini_service import get_gemini_service
from app.services.knowledge_base import get_knowledge_base
from app.services.sarvam_service import get_sarvam_service
from app.services.voice_service import get_voice_service

settings = get_settings()
install_log_redaction()

app = FastAPI(
    title="GramAI API",
    description=(
        "Multilingual AI voice assistant backend for rural citizens and farmers. "
        "Grounded in verified official Indian government schemes with explicit integration mode reporting."
    ),
    version="1.0.0",
)


@app.middleware("http")
async def restrict_public_tunnel_routes(request: Request, call_next):
    """
    Enforces strict network exposure policy for reverse-proxied / public requests:
    - Direct loopback requests (local React browser simulator & tests) are unaffected.
    - When TUNNEL_ONLY_WS=true (default, local ngrok mode), ALL proxied HTTP routes
      return 403 so only /api/exotel/ws/voicebot is reachable publicly.
    - When TUNNEL_ONLY_WS=false (cloud deployment mode), only explicitly allowlisted
      public HTTP routes are served, with request size limits and per-IP rate limits.
      Privileged endpoints (/api/exotel/outbound) and direct paid-provider endpoints
      (/api/voice/asr, /api/voice/tts, /api/voice/sarvam/*, /api/voice/translate) and
      /docs remain blocked remotely.
    """
    if is_direct_local_request(request):
        return await call_next(request)

    active_settings = get_settings()
    if active_settings.tunnel_only_ws:
        return JSONResponse(
            status_code=403,
            content={"detail": "Public tunnel is restricted to /api/exotel/ws/voicebot only."},
        )

    path = request.url.path
    if not is_public_cloud_route(
        request.method,
        path,
        allow_demo_calls=active_settings.allow_public_demo_calls,
    ):
        return JSONResponse(
            status_code=403,
            content={"detail": "Forbidden: route is not publicly accessible in cloud mode."},
        )

    # Enforce request body size limit on mutating requests (defends against oversized payloads)
    if request.method in ("POST", "PUT", "PATCH"):
        max_bytes = active_settings.max_request_body_bytes
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > max_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": f"Request body too large (max {max_bytes} bytes)."},
                    )
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
        body = await request.body()
        if len(body) > max_bytes:
            return JSONResponse(
                status_code=413,
                content={"detail": f"Request body too large (max {max_bytes} bytes)."},
            )

    # Per-IP rate limiting on public read/search/eligibility endpoints (skip health check & OPTIONS)
    norm_path = path if path == "/" else path.rstrip("/")
    if (
        request.method != "OPTIONS"
        and norm_path not in ("/", "/api/health", "/api/exotel/passthru", "/api/exotel/gather")
        and not norm_path.startswith("/api/call/")
    ):
        ip = get_client_ip(request)
        if not rate_limiter.check(
            "public_read",
            ip,
            active_settings.rate_limit_public_reads,
            active_settings.rate_limit_window_seconds,
        ):
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please wait and try again."},
            )

    return await call_next(request)


# Registered after the HTTP middleware so CORS headers apply cleanly to allowed responses
# including 403/413/429 errors. Note: CORS / Origin headers are never used as authentication.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "HEAD", "OPTIONS"],
    allow_headers=["Content-Type", "X-Exotel-Token", "X-GramAI-Token"],
)

app.include_router(schemes.router)
app.include_router(call.router)
app.include_router(voice.router)
app.include_router(exotel.router)


@app.get("/")
def root():
    return {
        "name": "GramAI API",
        "status": "ok",
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health")
def health():
    kb = get_knowledge_base()
    gemini = get_gemini_service()
    voice_svc = get_voice_service()
    sarvam_svc = get_sarvam_service()
    exotel_svc = get_exotel_service()
    return {
        "status": "healthy",
        "schemes_loaded": kb.count(),
        "supported_languages": ["hi", "gu", "en"],
        "integrations": {
            "gemini": {
                "mode": gemini.mode,
                "configured": settings.gemini_configured,
                "model": settings.gemini_model,
            },
            "sarvam_voice": {
                "mode": sarvam_svc.mode,
                "configured": settings.sarvam_configured,
                "stt_model": settings.sarvam_stt_model,
                "tts_model": settings.sarvam_tts_model,
                "tts_speaker": settings.sarvam_tts_speaker,
                "telephony_ready_rates": [8000, 16000],
            },
            "bhashini_voice": {
                "mode": voice_svc.mode,
                "configured": settings.bhashini_configured,
            },
            "exotel_telephony": {
                "mode": exotel_svc.mode,
                "configured": settings.exotel_configured,
                "exophone": settings.exotel_exophone or None,
                "webhooks": exotel_svc.webhook_urls(),
            },
        },
        "data_integrity": "All 12 scheme records are grounded in verified official .gov.in / .nic.in portals.",
    }
