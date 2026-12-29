from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Deployment / Security Mode Flags
    # Default True preserves strict local ngrok isolation (only /api/exotel/ws/voicebot allowed publicly).
    tunnel_only_ws: bool = True
    # Default False keeps /api/call/* protected unless explicitly opted in for cloud demo mode.
    allow_public_demo_calls: bool = False

    # Server-side abuse protection / limits (public HTTP & demo calls)
    max_request_body_bytes: int = 16384  # 16 KB
    max_call_sessions: int = 200
    max_turns_per_session: int = 30
    session_ttl_seconds: int = 1800  # 30 minutes
    rate_limit_window_seconds: int = 60
    rate_limit_public_reads: int = 60
    rate_limit_demo_calls: int = 20
    rate_limit_call_starts: int = 5

    # Gemini API
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # BHASHINI ULCA Pipeline (Optional)
    bhashini_user_id: str = ""
    bhashini_ulca_api_key: str = ""
    bhashini_inference_api_key: str = ""
    bhashini_config_url: str = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
    bhashini_inference_url: str = "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"

    # Sarvam AI Speech API (STT / TTS for telephony & Indic voices)
    sarvam_api_key: str = ""
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_stt_model: str = "saaras:v4"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker: str = "shubh"

    # Exotel Telephony
    exotel_api_key: str = ""
    exotel_api_token: str = ""
    exotel_account_sid: str = ""
    exotel_subdomain: str = "api.in.exotel.com"
    exotel_flow_base_url: str = "https://my.mum1.exotel.com"
    exotel_exophone: str = ""
    exotel_flow_app_id: str = ""
    exotel_webhook_token: str = ""
    exotel_default_language: str = "hi"
    exotel_ws_sample_rate: int = 8000
    public_webhook_base_url: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def bhashini_configured(self) -> bool:
        return bool(
            self.bhashini_inference_api_key.strip()
            or (self.bhashini_user_id.strip() and self.bhashini_ulca_api_key.strip())
        )

    @property
    def sarvam_configured(self) -> bool:
        return bool(self.sarvam_api_key.strip())

    @property
    def exotel_configured(self) -> bool:
        return bool(
            self.exotel_api_key.strip()
            and self.exotel_api_token.strip()
            and self.exotel_account_sid.strip()
            and self.exotel_exophone.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
