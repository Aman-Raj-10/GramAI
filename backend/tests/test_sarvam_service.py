from fastapi.testclient import TestClient

from app.main import app
from app.services.sarvam_service import strip_wav_header, to_sarvam_lang_code, wrap_pcm_as_wav

client = TestClient(app)


def test_sarvam_language_mapping():
    assert to_sarvam_lang_code("hi") == "hi-IN"
    assert to_sarvam_lang_code("gu") == "gu-IN"
    assert to_sarvam_lang_code("en") == "en-IN"
    assert to_sarvam_lang_code("unknown") == "unknown"


def test_pcm_wav_roundtrip_for_exotel_telephony():
    pcm = b"\x00\x00\x10\x00\xf0\xff\x00\x00" * 100
    wav_bytes = wrap_pcm_as_wav(pcm, sample_rate=8000, channels=1, sample_width=2)
    assert wav_bytes.startswith(b"RIFF")
    extracted = strip_wav_header(wav_bytes)
    assert extracted == pcm


def test_sarvam_status_endpoint_does_not_expose_keys():
    resp = client.get("/api/voice/sarvam/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["mode"] in ("LIVE_SARVAM", "UNCONFIGURED")
    assert "hi-IN" in data["supported_languages"]
    assert "gu-IN" in data["supported_languages"]
    assert "en-IN" in data["supported_languages"]
    assert 8000 in data["telephony_sample_rates"]
    assert "api_key" not in str(data).lower()
