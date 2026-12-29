from fastapi.testclient import TestClient

from app.main import app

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


def test_exotel_gather_handles_dtmf_and_speech():
    r1 = client.post(
        "/api/exotel/gather",
        json={"CallSid": "CA999", "Digits": "1"},
    )
    assert r1.status_code == 200
    assert r1.json()["language"] == "hi"

    r2 = client.post(
        "/api/exotel/gather",
        json={"CallSid": "CA999", "SpeechResult": "पीएम किसान योजना 6000"},
    )
    assert r2.status_code == 200
    assert "किसान" in r2.json()["spoken_summary"]


def test_exotel_outbound_refuses_to_fake_call_when_unconfigured():
    r = client.post("/api/exotel/outbound", json={"to_number": "+919876543210", "language": "hi"})
    assert r.status_code == 503
    assert r.json()["detail"]["placed"] is False
    assert r.json()["detail"]["mode"] == "SIMULATOR"


def test_bhashini_voice_reports_unconfigured_honestly():
    r = client.get("/api/voice/status")
    assert r.status_code == 200
    assert r.json()["mode"] in ("LIVE_BHASHINI", "BROWSER_SPEECH_OR_TEXT")

    tts = client.post("/api/voice/tts", json={"text": "नमस्ते", "language": "hi"})
    assert tts.status_code == 200
    assert tts.json()["audio_base64"] is None
    assert tts.json()["configured"] is False
