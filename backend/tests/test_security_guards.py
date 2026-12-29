from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

client = TestClient(app)


def test_webhooks_reject_missing_or_invalid_token_when_configured(monkeypatch):
    monkeypatch.setattr(get_settings(), "exotel_webhook_token", "test-strong-token-123")

    for path in ("/api/exotel/passthru?CallSid=CA1", "/api/exotel/gather"):
        r_missing = client.post(path, json={"CallSid": "CA1"})
        assert r_missing.status_code == 401

        r_wrong = client.post(path, headers={"X-Exotel-Token": "wrong-token"}, json={"CallSid": "CA1"})
        assert r_wrong.status_code == 401

    r_ok = client.post(
        "/api/exotel/passthru?CallSid=CA1&token=test-strong-token-123",
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "OK"


def test_remote_ngrok_requests_blocked_on_sensitive_endpoints(monkeypatch):
    monkeypatch.setattr(get_settings(), "exotel_webhook_token", "test-strong-token-123")
    ngrok_headers = {
        "X-Forwarded-For": "203.0.113.42",
        "X-Forwarded-Host": "demo.ngrok-free.app",
    }

    # Outbound call endpoint blocked via ngrok without token
    r_out = client.post("/api/exotel/outbound", json={"to_number": "+919876543210"}, headers=ngrok_headers)
    assert r_out.status_code == 403

    # Paid Sarvam endpoints blocked via ngrok without token
    r_tts = client.post("/api/voice/sarvam/tts", json={"text": "नमस्ते", "language": "hi"}, headers=ngrok_headers)
    assert r_tts.status_code == 403
    r_stt = client.post("/api/voice/sarvam/stt", json={"audio_base64": "AAAA"}, headers=ngrok_headers)
    assert r_stt.status_code == 403

    # Gemini call simulator blocked via ngrok without token
    r_call = client.post("/api/call/start", json={"language": "hi"}, headers=ngrok_headers)
    assert r_call.status_code == 403

    # Direct local browser simulator (no proxy headers) STILL works without token
    r_local = client.post("/api/call/start", json={"language": "hi"})
    assert r_local.status_code == 200

    # Remote request WITH valid token is ALSO blocked on non-Voicebot HTTP routes
    r_out_auth = client.post(
        "/api/exotel/outbound",
        json={"to_number": "+919876543210"},
        headers={**ngrok_headers, "X-GramAI-Token": "test-strong-token-123"},
    )
    assert r_out_auth.status_code == 403

    # Unrelated public read/docs endpoints blocked through ngrok tunnel
    for public_path in ("/api/health", "/api/schemes", "/api/exotel/status", "/api/voice/sarvam/status", "/docs"):
        r_pub = client.get(public_path, headers=ngrok_headers)
        assert r_pub.status_code == 403, f"Expected 403 on proxied {public_path}, got {r_pub.status_code}"

    # Direct local health and outbound (unconfigured -> 503) remain functional
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/exotel/outbound", json={"to_number": "+919876543210"}).status_code == 503


from app.security import redact_sensitive_url


def test_path_token_ws_auth_and_log_redaction(monkeypatch):
    import pytest
    from starlette.websockets import WebSocketDisconnect

    monkeypatch.setattr(get_settings(), "exotel_webhook_token", "valid-path-tok-xyz")

    # Wrong path token rejected with 1008
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/api/exotel/ws/voicebot/wrong-path-tok"):
            pass
    assert exc_info.value.code == 1008

    # Valid path token accepted cleanly
    with client.websocket_connect("/api/exotel/ws/voicebot/valid-path-tok-xyz") as ws:
        ws.send_json({"event": "connected"})
        ws.send_json({"event": "stop"})

    # Redaction covers both path tokens and query string tokens
    assert "[REDACTED]" in redact_sensitive_url("/api/exotel/ws/voicebot/valid-path-tok-xyz")
    assert "valid-path-tok-xyz" not in redact_sensitive_url("/api/exotel/ws/voicebot/valid-path-tok-xyz")
    assert "valid-path-tok-xyz" not in redact_sensitive_url("/api/exotel/ws/voicebot?sample-rate=8000&token=valid-path-tok-xyz")


def test_status_endpoints_never_expose_secret_values(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "exotel_webhook_token", "super-secret-webhook-tok")
    monkeypatch.setattr(s, "gemini_api_key", "super-secret-gemini-key")
    monkeypatch.setattr(s, "sarvam_api_key", "super-secret-sarvam-key")
    monkeypatch.setattr(s, "exotel_api_token", "super-secret-exotel-tok")

    for url in ("/api/health", "/api/exotel/status", "/api/voice/sarvam/status"):
        body = client.get(url).text
        assert "super-secret-webhook-tok" not in body
        assert "super-secret-gemini-key" not in body
        assert "super-secret-sarvam-key" not in body
        assert "super-secret-exotel-tok" not in body
