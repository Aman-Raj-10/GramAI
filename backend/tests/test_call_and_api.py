from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_reports_honest_modes():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["schemes_loaded"] == 12
    assert data["integrations"]["gemini"]["mode"] in ("LIVE_GEMINI", "LOCAL_RAG_FALLBACK")
    assert data["integrations"]["bhashini_voice"]["mode"] in ("LIVE_BHASHINI", "BROWSER_SPEECH_OR_TEXT")
    assert data["integrations"]["exotel_telephony"]["mode"] in ("LIVE_EXOTEL", "SIMULATOR")


def test_list_and_get_schemes_multilingual():
    resp = client.get("/api/schemes?language=hi")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 12

    detail = client.get("/api/schemes/pm-kisan?language=gu")
    assert detail.status_code == 200
    d = detail.json()
    assert d["source"]["portal_url"] == "https://pmkisan.gov.in"
    assert "PM-KISAN" in d["name"]


def test_eligibility_endpoint():
    resp = client.post(
        "/api/eligibility",
        json={
            "language": "en",
            "profile": {
                "state": "Gujarat",
                "is_rural": True,
                "age": 35,
                "is_farmer": True,
                "owns_land": True,
                "land_hectares": 1.5,
                "is_income_tax_payer": False,
                "is_govt_employee": False,
            },
        },
    )
    assert resp.status_code == 200
    results = {r["scheme_id"]: r for r in resp.json()}
    assert results["pm-kisan"]["status"] == "eligible"
    assert results["ikhedut-gujarat"]["status"] == "eligible"


def test_call_simulator_flow_and_dtmf_switch():
    start = client.post("/api/call/start", json={"language": "en"})
    assert start.status_code == 200
    s_data = start.json()
    sid = s_data["session_id"]
    assert s_data["detected_intent"] == "greeting"

    # Switch to Gujarati with DTMF 2
    sw = client.post("/api/call/turn", json={"session_id": sid, "user_text": "2", "dtmf_digit": "2"})
    assert sw.status_code == 200
    assert sw.json()["language"] == "gu"

    # Ask in Gujarati about Gujarat scheme & profile
    turn = client.post(
        "/api/call/turn",
        json={
            "session_id": sid,
            "user_text": "ગુજરાતમાં 1.5 હેક્ટર જમીન છે, ટ્રેક્ટર સબસિડી આઈ-ખેડૂત",
        },
    )
    assert turn.status_code == 200
    t_data = turn.json()
    assert t_data["language"] == "gu"
    assert t_data["extracted_profile"]["state"] == "Gujarat"
    assert t_data["extracted_profile"]["land_hectares"] == 1.5
    assert any(s["portal_url"] == "https://ikhedut.gujarat.gov.in" for s in t_data["sources"])
    assert t_data["ai_mode"] in ("LIVE_GEMINI", "LOCAL_RAG_FALLBACK")

    summary = client.get(f"/api/call/{sid}")
    assert summary.status_code == 200
    assert len(summary.json()["transcript"]) >= 4
