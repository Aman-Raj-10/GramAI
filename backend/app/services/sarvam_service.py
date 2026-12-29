from __future__ import annotations

import base64
import io
import logging
import wave
from typing import Any, Dict, Literal, Optional

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

SarvamMode = Literal["LIVE_SARVAM", "UNCONFIGURED"]

_BCP47_MAP: Dict[str, str] = {
    "hi": "hi-IN",
    "gu": "gu-IN",
    "en": "en-IN",
    "hi-IN": "hi-IN",
    "gu-IN": "gu-IN",
    "en-IN": "en-IN",
    "unknown": "unknown",
}

_VALID_SAMPLE_RATES = {8000, 16000, 22050, 24000, 32000, 44100, 48000}


def to_sarvam_lang_code(language: str) -> str:
    return _BCP47_MAP.get((language or "hi").strip(), "hi-IN")


def wrap_pcm_as_wav(
    pcm_bytes: bytes,
    sample_rate: int = 8000,
    channels: int = 1,
    sample_width: int = 2,
) -> bytes:
    """Wraps raw linear16 PCM bytes (e.g. from Exotel Voicebot WebSocket) in a valid WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def strip_wav_header(wav_bytes: bytes) -> bytes:
    """Extracts raw PCM frames from a WAV byte payload for Exotel Voicebot streaming."""
    if not wav_bytes.startswith(b"RIFF"):
        return wav_bytes
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            return wf.readframes(wf.getnframes())
    except wave.Error:
        return wav_bytes


class SarvamSpeechService:
    """
    Sarvam AI Speech-to-Text (STT) and Text-to-Speech (TTS) adapter.
    Supports Hindi (hi-IN), Gujarati (gu-IN), and English (en-IN), including
    8 kHz / 16 kHz telephony audio formats ready for Exotel Voicebot integration.
    Never logs, prints, or exposes SARVAM_API_KEY.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def mode(self) -> SarvamMode:
        return "LIVE_SARVAM" if self.settings.sarvam_configured else "UNCONFIGURED"

    def _headers(self, json_body: bool = False) -> Dict[str, str]:
        key = self.settings.sarvam_api_key.strip()
        if not key:
            raise RuntimeError("SARVAM_API_KEY is not configured in environment variables.")
        headers = {"api-subscription-key": key}
        if json_body:
            headers["Content-Type"] = "application/json"
        return headers

    def _base_url(self) -> str:
        return self.settings.sarvam_base_url.rstrip("/")

    async def synthesize_speech(
        self,
        text: str,
        language: str = "hi",
        sample_rate: int = 22050,
        output_audio_codec: Optional[str] = "wav",
        speaker: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Calls POST https://api.sarvam.ai/text-to-speech.
        Returns dict with mode, configured, audio_base64, sample_rate, codec, language_code, model, speaker.
        """
        if not self.settings.sarvam_configured:
            return {
                "mode": "UNCONFIGURED",
                "configured": False,
                "audio_base64": None,
                "message": "SARVAM_API_KEY is not configured in environment variables.",
            }

        rate = sample_rate if sample_rate in _VALID_SAMPLE_RATES else 22050
        lang_code = to_sarvam_lang_code(language)
        selected_model = (model or self.settings.sarvam_tts_model).strip()
        selected_speaker = (speaker or self.settings.sarvam_tts_speaker).strip()

        payload: Dict[str, Any] = {
            "text": text[:2500],
            "language_code": lang_code,
            "model": selected_model,
            "speaker": selected_speaker,
            "speech_sample_rate": rate,
        }
        if output_audio_codec:
            payload["output_audio_codec"] = output_audio_codec

        url = f"{self._base_url()}/text-to-speech"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload, headers=self._headers(json_body=True))
            resp.raise_for_status()
            data = resp.json()

        audios = data.get("audios") or []
        audio_b64 = audios[0] if audios else ""
        return {
            "mode": "LIVE_SARVAM",
            "configured": True,
            "audio_base64": audio_b64,
            "language_code": lang_code,
            "model": selected_model,
            "speaker": selected_speaker,
            "sample_rate": rate,
            "output_audio_codec": output_audio_codec or "wav",
            "request_id": data.get("request_id"),
        }

    async def synthesize_telephony_pcm(
        self,
        text: str,
        language: str = "hi",
        sample_rate: int = 8000,
    ) -> bytes:
        """Synthesizes 8 kHz (or 16 kHz) raw linear16 mono PCM bytes ready for Exotel Voicebot streaming."""
        res = await self.synthesize_speech(
            text=text,
            language=language,
            sample_rate=sample_rate,
            output_audio_codec="wav",
        )
        raw_b64 = res.get("audio_base64") or ""
        if not raw_b64:
            return b""
        wav_bytes = base64.b64decode(raw_b64)
        return strip_wav_header(wav_bytes)

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        language: str = "hi",
        filename: str = "audio.wav",
        content_type: str = "audio/wav",
        mode: str = "transcribe",
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Calls POST https://api.sarvam.ai/speech-to-text (multipart/form-data)."""
        if not self.settings.sarvam_configured:
            return {
                "mode": "UNCONFIGURED",
                "configured": False,
                "transcript": None,
                "message": "SARVAM_API_KEY is not configured in environment variables.",
            }

        lang_code = to_sarvam_lang_code(language)
        selected_model = (model or self.settings.sarvam_stt_model).strip()

        form_data: Dict[str, str] = {
            "model": selected_model,
            "language_code": lang_code,
        }
        if mode and selected_model.startswith("saaras"):
            form_data["mode"] = mode

        files = {"file": (filename, audio_bytes, content_type)}
        url = f"{self._base_url()}/speech-to-text"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, data=form_data, files=files, headers=self._headers(json_body=False))
            resp.raise_for_status()
            data = resp.json()

        return {
            "mode": "LIVE_SARVAM",
            "configured": True,
            "transcript": data.get("transcript", ""),
            "language_code": data.get("language_code", lang_code),
            "model": selected_model,
            "request_id": data.get("request_id"),
        }

    async def transcribe_telephony_pcm(
        self,
        pcm_bytes: bytes,
        language: str = "hi",
        sample_rate: int = 8000,
    ) -> Dict[str, Any]:
        """Wraps raw 16-bit mono PCM (Exotel Voicebot format) into WAV and transcribes via Sarvam STT."""
        wav_bytes = wrap_pcm_as_wav(pcm_bytes, sample_rate=sample_rate, channels=1, sample_width=2)
        return await self.transcribe_audio(
            audio_bytes=wav_bytes,
            language=language,
            filename="exotel_chunk.wav",
            content_type="audio/wav",
        )


_sarvam_instance: Optional[SarvamSpeechService] = None


def get_sarvam_service() -> SarvamSpeechService:
    global _sarvam_instance
    if _sarvam_instance is None:
        _sarvam_instance = SarvamSpeechService()
    return _sarvam_instance
