from __future__ import annotations

import logging
from typing import Any, Dict, Literal, Optional

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

VoiceMode = Literal["LIVE_BHASHINI", "BROWSER_SPEECH_OR_TEXT"]


class BhashiniVoiceService:
    """
    Real two-step BHASHINI ULCA inference pipeline adapter (ASR, NMT, TTS).
    - Config endpoint: POST /ulca/apis/v0/model/getModelsPipeline
      Headers: userID, ulcaApiKey
    - Compute endpoint: POST /services/inference/pipeline
      Header: Authorization: <INFERENCE_API_KEY> (raw string, no Bearer prefix)

    When BHASHINI env vars are unset, reports BROWSER_SPEECH_OR_TEXT honestly
    and never returns fabricated audio bytes.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def mode(self) -> VoiceMode:
        return "LIVE_BHASHINI" if self.settings.bhashini_configured else "BROWSER_SPEECH_OR_TEXT"

    async def fetch_pipeline_config(
        self,
        task_type: Literal["asr", "translation", "tts"],
        source_lang: str,
        target_lang: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not (self.settings.bhashini_user_id and self.settings.bhashini_ulca_api_key):
            raise RuntimeError(
                "BHASHINI_USER_ID and BHASHINI_ULCA_API_KEY are required for pipeline config lookup."
            )

        lang_cfg: Dict[str, str] = {"sourceLanguage": source_lang}
        if target_lang:
            lang_cfg["targetLanguage"] = target_lang

        payload = {
            "pipelineTasks": [{"taskType": task_type, "config": {"language": lang_cfg}}],
            "pipelineRequestConfig": {"inferenceApiKey": True},
        }
        headers = {
            "Content-Type": "application/json",
            "userID": self.settings.bhashini_user_id,
            "ulcaApiKey": self.settings.bhashini_ulca_api_key,
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(self.settings.bhashini_config_url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()

    async def _run_inference(self, payload: Dict[str, Any], inference_key: Optional[str] = None) -> Dict[str, Any]:
        key = (inference_key or self.settings.bhashini_inference_api_key).strip()
        if not key:
            raise RuntimeError("BHASHINI_INFERENCE_API_KEY is not configured.")
        headers = {
            "Content-Type": "application/json",
            "Authorization": key,  # BHASHINI Dhruva expects raw key without Bearer prefix
        }
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(self.settings.bhashini_inference_url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()

    async def transcribe_audio(
        self,
        audio_base64: str,
        language: str = "hi",
        audio_format: str = "wav",
        sampling_rate: int = 16000,
    ) -> Dict[str, Any]:
        if not self.settings.bhashini_configured:
            return {
                "mode": "BROWSER_SPEECH_OR_TEXT",
                "configured": False,
                "message": "BHASHINI credentials are not set. Use Browser Web Speech API or text input.",
            }

        service_id = None
        inf_key = self.settings.bhashini_inference_api_key or None
        if self.settings.bhashini_user_id and self.settings.bhashini_ulca_api_key:
            cfg = await self.fetch_pipeline_config("asr", source_lang=language)
            task_cfg = cfg.get("pipelineResponseConfig", [{}])[0]
            candidates = task_cfg.get("config", [])
            if candidates:
                service_id = candidates[0].get("serviceId")
            inf_key = inf_key or cfg.get("pipelineInferenceAPIEndPoint", {}).get("inferenceApiKey", {}).get("value")

        task_config: Dict[str, Any] = {
            "language": {"sourceLanguage": language},
            "audioFormat": audio_format,
            "samplingRate": sampling_rate,
        }
        if service_id:
            task_config["serviceId"] = service_id

        payload = {
            "pipelineTasks": [{"taskType": "asr", "config": task_config}],
            "inputData": {"audio": [{"audioContent": audio_base64}]},
        }
        raw = await self._run_inference(payload, inference_key=inf_key)
        transcript = raw.get("pipelineResponse", [{}])[0].get("output", [{}])[0].get("source", "")
        return {"mode": "LIVE_BHASHINI", "configured": True, "transcript": transcript, "language": language}

    async def synthesize_speech(
        self,
        text: str,
        language: str = "hi",
        gender: str = "female",
    ) -> Dict[str, Any]:
        if not self.settings.bhashini_configured:
            return {
                "mode": "BROWSER_SPEECH_OR_TEXT",
                "configured": False,
                "audio_base64": None,
                "message": "BHASHINI credentials are not set. Use Browser SpeechSynthesis for voice playback.",
            }

        service_id = None
        inf_key = self.settings.bhashini_inference_api_key or None
        if self.settings.bhashini_user_id and self.settings.bhashini_ulca_api_key:
            cfg = await self.fetch_pipeline_config("tts", source_lang=language)
            task_cfg = cfg.get("pipelineResponseConfig", [{}])[0]
            candidates = task_cfg.get("config", [])
            if candidates:
                service_id = candidates[0].get("serviceId")
            inf_key = inf_key or cfg.get("pipelineInferenceAPIEndPoint", {}).get("inferenceApiKey", {}).get("value")

        task_config: Dict[str, Any] = {
            "language": {"sourceLanguage": language},
            "gender": gender,
        }
        if service_id:
            task_config["serviceId"] = service_id

        payload = {
            "pipelineTasks": [{"taskType": "tts", "config": task_config}],
            "inputData": {"input": [{"source": text}]},
        }
        raw = await self._run_inference(payload, inference_key=inf_key)
        audio_b64 = raw.get("pipelineResponse", [{}])[0].get("audio", [{}])[0].get("audioContent", "")
        return {"mode": "LIVE_BHASHINI", "configured": True, "audio_base64": audio_b64, "language": language}

    async def translate_text(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
    ) -> Dict[str, Any]:
        if source_lang == target_lang:
            return {"mode": self.mode, "configured": self.settings.bhashini_configured, "translated_text": text}
        if not self.settings.bhashini_configured:
            return {
                "mode": "BROWSER_SPEECH_OR_TEXT",
                "configured": False,
                "translated_text": None,
                "message": "BHASHINI credentials are not set for NMT translation.",
            }

        service_id = None
        inf_key = self.settings.bhashini_inference_api_key or None
        if self.settings.bhashini_user_id and self.settings.bhashini_ulca_api_key:
            cfg = await self.fetch_pipeline_config("translation", source_lang=source_lang, target_lang=target_lang)
            task_cfg = cfg.get("pipelineResponseConfig", [{}])[0]
            candidates = task_cfg.get("config", [])
            if candidates:
                service_id = candidates[0].get("serviceId")
            inf_key = inf_key or cfg.get("pipelineInferenceAPIEndPoint", {}).get("inferenceApiKey", {}).get("value")

        task_config: Dict[str, Any] = {
            "language": {"sourceLanguage": source_lang, "targetLanguage": target_lang},
        }
        if service_id:
            task_config["serviceId"] = service_id

        payload = {
            "pipelineTasks": [{"taskType": "translation", "config": task_config}],
            "inputData": {"input": [{"source": text}]},
        }
        raw = await self._run_inference(payload, inference_key=inf_key)
        translated = raw.get("pipelineResponse", [{}])[0].get("output", [{}])[0].get("target", "")
        return {
            "mode": "LIVE_BHASHINI",
            "configured": True,
            "translated_text": translated,
            "source_lang": source_lang,
            "target_lang": target_lang,
        }


_voice_instance: Optional[BhashiniVoiceService] = None


def get_voice_service() -> BhashiniVoiceService:
    global _voice_instance
    if _voice_instance is None:
        _voice_instance = BhashiniVoiceService()
    return _voice_instance
