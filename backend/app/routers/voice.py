from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.voice_service import get_voice_service

router = APIRouter(prefix="/api/voice", tags=["voice-bhashini"])


class ASRRequest(BaseModel):
    audio_base64: str = Field(min_length=4)
    language: Literal["en", "hi", "gu"] = "hi"
    audio_format: str = "wav"
    sampling_rate: int = 16000


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    language: Literal["en", "hi", "gu"] = "hi"
    gender: Literal["male", "female"] = "female"


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    source_lang: Literal["en", "hi", "gu"]
    target_lang: Literal["en", "hi", "gu"]


@router.get("/status")
def voice_status():
    svc = get_voice_service()
    return {
        "mode": svc.mode,
        "configured": svc.settings.bhashini_configured,
        "supported_languages": ["hi", "gu", "en"],
        "provider": "BHASHINI ULCA Dhruva Pipeline" if svc.settings.bhashini_configured else "Browser Web Speech API / Text Fallback",
    }


@router.post("/asr")
async def speech_to_text(payload: ASRRequest):
    svc = get_voice_service()
    try:
        return await svc.transcribe_audio(
            audio_base64=payload.audio_base64,
            language=payload.language,
            audio_format=payload.audio_format,
            sampling_rate=payload.sampling_rate,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"BHASHINI ASR error: {exc}")


@router.post("/tts")
async def text_to_speech(payload: TTSRequest):
    svc = get_voice_service()
    try:
        return await svc.synthesize_speech(
            text=payload.text,
            language=payload.language,
            gender=payload.gender,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"BHASHINI TTS error: {exc}")


@router.post("/translate")
async def translate_text(payload: TranslateRequest):
    svc = get_voice_service()
    try:
        return await svc.translate_text(
            text=payload.text,
            source_lang=payload.source_lang,
            target_lang=payload.target_lang,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"BHASHINI NMT error: {exc}")
