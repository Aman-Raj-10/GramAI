import pytest

from app.config import get_settings


@pytest.fixture(autouse=True)
def isolate_from_real_credentials(monkeypatch):
    """
    Guarantees every automated test is isolated from real .env API keys and
    external services (Gemini, Sarvam, BHASHINI, Exotel).
    """
    settings = get_settings()
    for field in (
        "gemini_api_key",
        "bhashini_user_id",
        "bhashini_ulca_api_key",
        "bhashini_inference_api_key",
        "sarvam_api_key",
        "exotel_api_key",
        "exotel_api_token",
        "exotel_account_sid",
        "exotel_exophone",
        "exotel_flow_app_id",
        "exotel_webhook_token",
        "public_webhook_base_url",
    ):
        monkeypatch.setattr(settings, field, "")
