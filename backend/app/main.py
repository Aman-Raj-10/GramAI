from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.routers import call, exotel, schemes, voice
from app.security import install_log_redaction, is_direct_local_request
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def restrict_public_tunnel_routes(request: Request, call_next):
    """
    When accessed through a public tunnel / reverse proxy (e.g. ngrok),
    block all HTTP API routes so only the authenticated Exotel Voicebot
    WebSocket (/api/exotel/ws/voicebot) is reachable publicly.
    Direct loopback requests (local React browser simulator) are unaffected.
    """
    if not is_direct_local_request(request):
        return JSONResponse(
            status_code=403,
            content={"detail": "Public tunnel is restricted to /api/exotel/ws/voicebot only."},
        )
    return await call_next(request)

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
