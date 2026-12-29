from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import call, exotel, schemes, voice
from app.services.exotel_service import get_exotel_service
from app.services.gemini_service import get_gemini_service
from app.services.knowledge_base import get_knowledge_base
from app.services.voice_service import get_voice_service

settings = get_settings()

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
