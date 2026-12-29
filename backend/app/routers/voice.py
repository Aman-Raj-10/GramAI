from __future__ import annotations

import base64
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import require_local_or_token
from app.services.sarvam_service import get_sarvam_service
from app.services.voice_service import get_voice_service

router = APIRouter(prefix="/api/voice", tags=["voice-speech"])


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


class SarvamTTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    language: Literal["en", "hi", "gu"] = "hi"
    sample_rate: Literal[8000, 16000, 22050, 24000, 32000, 44100, 48000] = 22050
    output_audio_codec: Optional[str] = "wav"
    speaker: Optional[str] = None


class SarvamSTTRequest(BaseModel):
    audio_base64: str = Field(min_length=4)
    language: Literal["en", "hi", "gu", "unknown"] = "hi"
    audio_format: Literal["wav", "mp3", "pcm8k", "pcm16k", "webm", "ogg"] = "wav"
    sampling_rate: int = 8000


@router.get("/status")
def voice_status():
    svc = get_voice_service()
    return {
        "mode": svc.mode,
        "configured": svc.settings.bhashini_configured,
        "supported_languages": ["hi", "gu", "en"],
        "provider": "BHASHINI ULCA Dhruva Pipeline" if svc.settings.bhashini_configured else "Browser Web Speech API / Text Fallback",
    }


@router.post("/asr", dependencies=[Depends(require_local_or_token)])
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


@router.post("/tts", dependencies=[Depends(require_local_or_token)])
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


@router.get("/sarvam/status")
def sarvam_status():
    svc = get_sarvam_service()
    return {
        "mode": svc.mode,
        "configured": svc.settings.sarvam_configured,
        "supported_languages": ["hi-IN", "gu-IN", "en-IN"],
        "telephony_sample_rates": [8000, 16000],
        "stt_model": svc.settings.sarvam_stt_model,
        "tts_model": svc.settings.sarvam_tts_model,
        "tts_speaker": svc.settings.sarvam_tts_speaker,
    }


@router.post("/sarvam/tts", dependencies=[Depends(require_local_or_token)])
async def sarvam_text_to_speech(payload: SarvamTTSRequest):
    svc = get_sarvam_service()
    try:
        return await svc.synthesize_speech(
            text=payload.text,
            language=payload.language,
            sample_rate=payload.sample_rate,
            output_audio_codec=payload.output_audio_codec,
            speaker=payload.speaker,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Sarvam TTS error: {exc}")


@router.post("/sarvam/stt", dependencies=[Depends(require_local_or_token)])
async def sarvam_speech_to_text(payload: SarvamSTTRequest):
    svc = get_sarvam_service()
    try:
        raw_bytes = base64.b64decode(payload.audio_base64)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid base64 audio payload: {exc}")

    try:
        if payload.audio_format == "pcm8k":
            return await svc.transcribe_telephony_pcm(raw_bytes, language=payload.language, sample_rate=8000)
        if payload.audio_format == "pcm16k":
            return await svc.transcribe_telephony_pcm(raw_bytes, language=payload.language, sample_rate=16000)

        ext = payload.audio_format
        mime_map = {
            "wav": "audio/wav",
            "mp3": "audio/mpeg",
            "webm": "audio/webm",
            "ogg": "audio/ogg",
        }
        return await svc.transcribe_audio(
            audio_bytes=raw_bytes,
            language=payload.language,
            filename=f"audio.{ext}",
            content_type=mime_map.get(ext, "audio/wav"),
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Sarvam STT error: {exc}")


@router.post("/translate", dependencies=[Depends(require_local_or_token)])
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
