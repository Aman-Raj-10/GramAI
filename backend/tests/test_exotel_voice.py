from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services.exotel_service import ExotelService
from app.services.gemini_service import GeminiService

client = TestClient(app)


def test_exotel_passthru_get_and_post():
    g = client.get("/api/exotel/passthru?CallSid=CA123&From=%2B919876543210&To=%2B914412345678")
    assert g.status_code == 200
    assert g.json()["call_sid"] == "CA123"
    assert g.json()["status"] == "OK"

    p = client.post(
        "/api/exotel/passthru",
        json={
            "CallSid": "CA456",
            "StreamSid": "MZ789",
            "From": "+919876543210",
            "To": "+914412345678",
        },
    )
    assert p.status_code == 200
    assert p.json()["stream_sid"] == "MZ789"


def test_exotel_gather_handles_dtmf_and_speech(monkeypatch):
    # Enable fake Gemini key so Gather routes through the live Gemini code path deterministically
    monkeypatch.setattr(get_settings(), "gemini_api_key", "fake-test-gemini-key")

    r1 = client.post(
        "/api/exotel/gather",
        json={"CallSid": "CA999", "Digits": "1"},
    )
    assert r1.status_code == 200
    assert r1.json()["language"] == "hi"

    mock_gemini = AsyncMock(
        return_value=(
            "प्रधानमंत्री किसान सम्मान निधि (PM-KISAN) के तहत पात्र किसान परिवारों को ₹6,000 प्रति वर्ष मिलते हैं।",
            "पीएम-किसान योजना में पात्र किसान परिवारों को सालाना छह हजार रुपये मिलते हैं। क्या आपके नाम खेती की जमीन है?",
        )
    )
    with patch.object(GeminiService, "_call_gemini", mock_gemini):
        r2 = client.post(
            "/api/exotel/gather",
            json={"CallSid": "CA999", "SpeechResult": "पीएम किसान योजना 6000"},
        )

    assert r2.status_code == 200
    body = r2.json()
    assert body["ai_mode"] == "LIVE_GEMINI"
    assert "किसान" in body["spoken_summary"]
    mock_gemini.assert_awaited_once()


def test_exotel_outbound_refuses_to_fake_call_when_unconfigured():
    with patch.object(ExotelService, "initiate_outbound_call", new_callable=AsyncMock) as mock_call:
        r = client.post("/api/exotel/outbound", json={"to_number": "+919876543210", "language": "hi"})
        assert r.status_code == 503
        assert r.json()["detail"]["placed"] is False
        assert r.json()["detail"]["mode"] == "SIMULATOR"
        mock_call.assert_not_awaited()


def test_exotel_outbound_uses_rest_api_when_configured_mocked(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "exotel_api_key", "fake-key")
    monkeypatch.setattr(s, "exotel_api_token", "fake-token")
    monkeypatch.setattr(s, "exotel_account_sid", "fake-sid")
    monkeypatch.setattr(s, "exotel_exophone", "08000000000")

    fake_response = MagicMock()
    fake_response.raise_for_status.return_value = None
    fake_response.json.return_value = {"Call": {"Sid": "CA_MOCK_123", "Status": "queued"}}

    fake_client = AsyncMock()
    fake_client.post.return_value = fake_response
    fake_cm = AsyncMock()
    fake_cm.__aenter__.return_value = fake_client
    fake_cm.__aexit__.return_value = False

    with patch("app.services.exotel_service.httpx.AsyncClient", return_value=fake_cm):
        r = client.post("/api/exotel/outbound", json={"to_number": "+919876543210", "language": "hi"})

    assert r.status_code == 200
    data = r.json()
    assert data["mode"] == "LIVE_EXOTEL"
    assert data["placed"] is True
    assert data["call_sid"] == "CA_MOCK_123"
    fake_client.post.assert_awaited_once()


def test_bhashini_voice_reports_unconfigured_honestly():
    r = client.get("/api/voice/status")
    assert r.status_code == 200
    assert r.json()["mode"] in ("LIVE_BHASHINI", "BROWSER_SPEECH_OR_TEXT")

    tts = client.post("/api/voice/tts", json={"text": "नमस्ते", "language": "hi"})
    assert tts.status_code == 200
    assert tts.json()["audio_base64"] is None
    assert tts.json()["configured"] is False
