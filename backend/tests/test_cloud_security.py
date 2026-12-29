from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.security import rate_limiter
from app.services.call_manager import get_call_manager

client = TestClient(app)

CLOUD_HEADERS = {
    "X-Forwarded-For": "198.51.100.10",
    "X-Forwarded-Host": "gramai-api.onrender.com",
}


def _reset_state():
    rate_limiter.reset()
    get_call_manager()._sessions.clear()


def test_default_flags_preserve_strict_tunnel_isolation():
    s = get_settings()
    assert s.tunnel_only_ws is True
    assert s.allow_public_demo_calls is False


def test_cloud_mode_allowlist_and_blocked_privileged_routes(monkeypatch):
    _reset_state()
    s = get_settings()
    monkeypatch.setattr(s, "tunnel_only_ws", False)
    monkeypatch.setattr(s, "allow_public_demo_calls", False)
    monkeypatch.setattr(s, "exotel_webhook_token", "cloud-secret-tok-123")

    # Public allowlisted routes succeed
    for path in (
        "/",
        "/api/health",
        "/api/schemes",
        "/api/schemes/pm-kisan",
        "/api/voice/status",
        "/api/voice/sarvam/status",
        "/api/exotel/status",
    ):
        r = client.get(path, headers=CLOUD_HEADERS)
        assert r.status_code == 200, f"Expected 200 for {path}, got {r.status_code}"

    assert client.post("/api/search", json={"query": "pm kisan"}, headers=CLOUD_HEADERS).status_code == 200
    assert client.post("/api/eligibility", json={"profile": {"is_farmer": True}}, headers=CLOUD_HEADERS).status_code == 200

    # Demo call endpoints stay blocked when ALLOW_PUBLIC_DEMO_CALLS=false
    assert client.post("/api/call/start", json={"language": "hi"}, headers=CLOUD_HEADERS).status_code == 403

    # Privileged, direct paid-provider, and API doc routes stay blocked even with token + Origin header
    spoofed_headers = {
        **CLOUD_HEADERS,
        "Origin": "http://localhost:5173",
        "X-GramAI-Token": "cloud-secret-tok-123",
    }
    for method, path, body in (
        ("POST", "/api/exotel/outbound", {"to_number": "+919876543210"}),
        ("POST", "/api/voice/tts", {"text": "namaste", "language": "hi"}),
        ("POST", "/api/voice/asr", {"audio_base64": "AAAA"}),
        ("POST", "/api/voice/sarvam/tts", {"text": "namaste", "language": "hi"}),
        ("POST", "/api/voice/sarvam/stt", {"audio_base64": "AAAA"}),
        ("POST", "/api/voice/translate", {"text": "hello", "source_lang": "en", "target_lang": "hi"}),
        ("GET", "/docs", None),
        ("GET", "/redoc", None),
        ("GET", "/openapi.json", None),
    ):
        r = client.request(method, path, json=body, headers=spoofed_headers)
        assert r.status_code == 403, f"Expected 403 for {method} {path}, got {r.status_code}"

    # Exotel webhooks are allowlisted but still require valid token
    assert client.post("/api/exotel/passthru", json={"CallSid": "CA-CLOUD"}, headers=CLOUD_HEADERS).status_code == 401
    r_ok = client.post(
        "/api/exotel/passthru?CallSid=CA-CLOUD&token=cloud-secret-tok-123",
        headers=CLOUD_HEADERS,
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "OK"


def test_cloud_demo_calls_work_with_rate_limits_and_no_origin_auth(monkeypatch):
    _reset_state()
    s = get_settings()
    monkeypatch.setattr(s, "tunnel_only_ws", False)
    monkeypatch.setattr(s, "allow_public_demo_calls", True)
    monkeypatch.setattr(s, "rate_limit_call_starts", 2)
    monkeypatch.setattr(s, "rate_limit_demo_calls", 10)
    monkeypatch.setattr(s, "max_turns_per_session", 2)

    # Start & turn succeed in cloud demo mode
    r1 = client.post("/api/call/start", json={"language": "hi"}, headers=CLOUD_HEADERS)
    assert r1.status_code == 200
    sid = r1.json()["session_id"]

    t1 = client.post("/api/call/turn", json={"session_id": sid, "user_text": "PM Kisan"}, headers=CLOUD_HEADERS)
    assert t1.status_code == 200
    t2 = client.post("/api/call/turn", json={"session_id": sid, "user_text": "eligibility"}, headers=CLOUD_HEADERS)
    assert t2.status_code == 200

    # Turn limit enforced (max_turns_per_session=2)
    t3 = client.post("/api/call/turn", json={"session_id": sid, "user_text": "more info"}, headers=CLOUD_HEADERS)
    assert t3.status_code == 429

    # GET session summary allowed in demo mode
    assert client.get(f"/api/call/{sid}", headers=CLOUD_HEADERS).status_code == 200

    # Call-start rate limit enforced (2 allowed, 3rd rejected)
    r2 = client.post("/api/call/start", json={"language": "en"}, headers=CLOUD_HEADERS)
    assert r2.status_code == 200
    r3 = client.post("/api/call/start", json={"language": "gu"}, headers=CLOUD_HEADERS)
    assert r3.status_code == 429

    # Direct paid-provider / outbound routes remain blocked even in demo mode
    assert client.post(
        "/api/exotel/outbound",
        json={"to_number": "+919876543210"},
        headers={**CLOUD_HEADERS, "Origin": "http://localhost:5173"},
    ).status_code == 403


def test_cloud_mode_request_size_session_and_read_rate_limits(monkeypatch):
    _reset_state()
    s = get_settings()
    monkeypatch.setattr(s, "tunnel_only_ws", False)
    monkeypatch.setattr(s, "allow_public_demo_calls", True)
    monkeypatch.setattr(s, "max_request_body_bytes", 128)
    monkeypatch.setattr(s, "max_call_sessions", 1)
    monkeypatch.setattr(s, "rate_limit_public_reads", 2)

    # Oversized body rejected with 413
    big_payload = {"query": "a" * 300}
    r_big = client.post("/api/search", json=big_payload, headers=CLOUD_HEADERS)
    assert r_big.status_code == 413

    # Public read rate limit enforced (2 allowed, 3rd rejected)
    assert client.get("/api/schemes", headers=CLOUD_HEADERS).status_code == 200
    assert client.get("/api/schemes", headers=CLOUD_HEADERS).status_code == 200
    assert client.get("/api/schemes", headers=CLOUD_HEADERS).status_code == 429

    # Session limit enforced (max_call_sessions=1)
    assert client.post("/api/call/start", json={"language": "hi"}, headers=CLOUD_HEADERS).status_code == 200
    assert client.post("/api/call/start", json={"language": "en"}, headers=CLOUD_HEADERS).status_code == 429


def test_cors_exact_origin_header_behavior(monkeypatch):
    _reset_state()
    s = get_settings()
    monkeypatch.setattr(s, "tunnel_only_ws", False)
    monkeypatch.setattr(s, "allow_public_demo_calls", False)

    allowed = client.options(
        "/api/schemes",
        headers={
            **CLOUD_HEADERS,
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

    disallowed = client.options(
        "/api/schemes",
        headers={
            **CLOUD_HEADERS,
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert disallowed.headers.get("access-control-allow-origin") != "https://evil.example.com"


def test_cloud_mode_preserves_exotel_path_token_ws(monkeypatch):
    _reset_state()
    s = get_settings()
    monkeypatch.setattr(s, "tunnel_only_ws", False)
    monkeypatch.setattr(s, "exotel_webhook_token", "cloud-ws-tok-999")

    with client.websocket_connect("/api/exotel/ws/voicebot/cloud-ws-tok-999") as ws:
        ws.send_json({"event": "connected"})
        ws.send_json({"event": "stop"})
