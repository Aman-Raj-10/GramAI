import base64
import struct
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import get_settings
from app.main import app
from app.services.exotel_service import ExotelService
from app.services.gemini_service import GeminiService
from app.services.sarvam_service import SarvamSpeechService
from app.services.voicebot_bridge import VoicebotSessionState, chunk_pcm_for_exotel

client = TestClient(app)


def _tone_pcm_frame(amplitude: int = 4000, samples: int = 160) -> bytes:
    """20 ms frame at 8 kHz, 16-bit signed LE mono PCM (320 bytes)."""
    return struct.pack(f"<{samples}h", *([amplitude, -amplitude] * (samples // 2)))


def _silence_pcm_frame(samples: int = 160) -> bytes:
    """20 ms silence frame at 8 kHz, 16-bit mono PCM (320 bytes)."""
    return b"\x00" * (samples * 2)


def test_chunk_pcm_for_exotel_alignment():
    # 3,500 bytes at 8 kHz -> 1,600 + 1,600 + 320 (zero-padded multiple of 320)
    chunks_8k = chunk_pcm_for_exotel(b"\x01" * 3500, sample_rate=8000)
    assert len(chunks_8k) == 3
    assert len(chunks_8k[0]) == 1600
    assert len(chunks_8k[1]) == 1600
    assert len(chunks_8k[2]) == 320
    assert all(len(c) % 320 == 0 for c in chunks_8k)

    chunks_16k = chunk_pcm_for_exotel(b"\x02" * 6400, sample_rate=16000)
    assert len(chunks_16k) == 2
    assert len(chunks_16k[0]) == 3200


def test_mumbai_flow_url_and_ws_url(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "exotel_account_sid", "test-account-sid")
    monkeypatch.setattr(s, "exotel_flow_app_id", "999999")
    monkeypatch.setattr(s, "exotel_flow_base_url", "https://my.mum1.exotel.com")
    monkeypatch.setattr(s, "public_webhook_base_url", "https://demo.ngrok-free.app")

    svc = ExotelService()
    assert svc.build_flow_url() == "https://my.mum1.exotel.com/test-account-sid/exoml/start_voice/999999"

    urls = svc.webhook_urls()
    assert urls["voicebot_ws_url"] == "wss://demo.ngrok-free.app/api/exotel/ws/voicebot/<YOUR_EXOTEL_WEBHOOK_TOKEN>"
    assert urls["voicebot_ws_query_url"] == "wss://demo.ngrok-free.app/api/exotel/ws/voicebot?sample-rate=8000"
    assert urls["passthru_url"] == "https://demo.ngrok-free.app/api/exotel/passthru"


def test_echo_protection_ignores_media_until_mark():
    state = VoicebotSessionState(default_language="hi", sample_rate=8000)
    state.mark_playback_started("turn_1_end", pcm_len=3200)
    assert state.is_speaking is True
    assert state.can_accept_audio() is False
    # Speech sent while bot is speaking must be ignored
    assert state.push_media(_tone_pcm_frame()) is None
    # Matching mark releases echo guard
    state.mark_playback_finished("turn_1_end")
    assert state.is_speaking is False
    assert state.can_accept_audio() is True


def test_voicebot_ws_rejects_invalid_token_when_auth_enabled(monkeypatch):
    monkeypatch.setattr(get_settings(), "exotel_webhook_token", "super-secret-test-token")

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/api/exotel/ws/voicebot?token=wrong-token"):
            pass
    assert exc_info.value.code == 1008


def test_voicebot_ws_enforces_concurrent_session_limit(monkeypatch):
    import app.services.voicebot_bridge as vb

    monkeypatch.setattr(vb, "MAX_CONCURRENT_VOICEBOT_SESSIONS", 1)
    monkeypatch.setattr(vb, "_active_voicebot_sessions", 1)
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/api/exotel/ws/voicebot"):
            pass
    assert exc_info.value.code == 1013


def test_voicebot_ws_full_turn_taking_dtmf_and_cleanup(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "sarvam_api_key", "fake-sarvam-key")
    monkeypatch.setattr(s, "gemini_api_key", "fake-gemini-key")
    monkeypatch.setattr(s, "exotel_webhook_token", "valid-ws-token")

    fake_pcm = b"\x11" * 3200  # 2 chunks of 1,600 bytes @ 8 kHz
    mock_tts = AsyncMock(return_value=fake_pcm)
    mock_stt = AsyncMock(return_value={"transcript": "पीएम किसान योजना की जानकारी दें", "language_code": "hi-IN"})
    mock_gemini = AsyncMock(
        return_value=(
            "PM-KISAN के तहत पात्र किसान परिवारों को ₹6,000 प्रति वर्ष मिलते हैं।",
            "पीएम-किसान में पात्र किसानों को सालाना छह हजार रुपये मिलते हैं। क्या आपके नाम जमीन है?",
        )
    )

    def _recv_turn(ws):
        """Reads outbound media chunks until the trailing mark event."""
        media_chunks = []
        while True:
            msg = ws.receive_json()
            if msg["event"] == "media":
                media_chunks.append(base64.b64decode(msg["media"]["payload"]))
            elif msg["event"] == "mark":
                return media_chunks, msg["mark"]["name"]

    with (
        patch.object(SarvamSpeechService, "synthesize_telephony_pcm", mock_tts),
        patch.object(SarvamSpeechService, "transcribe_telephony_pcm", mock_stt),
        patch.object(GeminiService, "_call_gemini", mock_gemini),
    ):
        with client.websocket_connect("/api/exotel/ws/voicebot?sample-rate=8000&token=valid-ws-token") as ws:
            ws.send_json({"event": "connected"})
            ws.send_json(
                {
                    "event": "start",
                    "stream_sid": "MZ_TEST_1",
                    "start": {
                        "stream_sid": "MZ_TEST_1",
                        "call_sid": "CA_TEST_1",
                        "from": "+919876543210",
                        "to": "08000000000",
                        "media_format": {"sample_rate": "8000"},
                        "custom_parameters": {"lang": "hi"},
                    },
                }
            )

            # 1. Greeting streamed as two 1,600-byte PCM chunks + mark
            chunks, mark_name = _recv_turn(ws)
            assert [len(c) for c in chunks] == [1600, 1600]
            assert mark_name == "gramai_turn_1_end"

            # Acknowledge mark so echo guard releases
            ws.send_json({"event": "mark", "stream_sid": "MZ_TEST_1", "mark": {"name": mark_name}})

            # 2. Send 360 ms of speech + 1000 ms of silence to trigger natural turn-taking
            speech_b64 = base64.b64encode(_tone_pcm_frame()).decode("ascii")
            silence_b64 = base64.b64encode(_silence_pcm_frame()).decode("ascii")
            for _ in range(18):  # 360 ms speech
                ws.send_json({"event": "media", "stream_sid": "MZ_TEST_1", "media": {"payload": speech_b64}})
            for _ in range(50):  # 1,000 ms silence
                ws.send_json({"event": "media", "stream_sid": "MZ_TEST_1", "media": {"payload": silence_b64}})

            chunks2, mark2 = _recv_turn(ws)
            assert len(chunks2) == 2
            assert mark2 == "gramai_turn_2_end"
            mock_stt.assert_awaited_once()
            mock_gemini.assert_awaited_once()
            ws.send_json({"event": "mark", "stream_sid": "MZ_TEST_1", "mark": {"name": mark2}})

            # 3. DTMF '2' switches language to Gujarati and streams Gujarati greeting
            ws.send_json({"event": "dtmf", "stream_sid": "MZ_TEST_1", "dtmf": {"digit": "2"}})
            chunks3, mark3 = _recv_turn(ws)
            assert len(chunks3) == 2
            assert mark3 == "gramai_turn_3_end"
            # Verify Sarvam TTS was invoked with language='gu'
            assert mock_tts.call_args_list[-1].kwargs["language"] == "gu"

            # 4. Graceful stop
            ws.send_json({"event": "stop", "stream_sid": "MZ_TEST_1"})


def test_voicebot_ws_survives_stt_failure_gracefully(monkeypatch):
    monkeypatch.setattr(get_settings(), "sarvam_api_key", "fake-sarvam-key")

    mock_tts = AsyncMock(return_value=b"\x00" * 1600)
    mock_stt = AsyncMock(side_effect=RuntimeError("Temporary Sarvam STT outage"))

    with (
        patch.object(SarvamSpeechService, "synthesize_telephony_pcm", mock_tts),
        patch.object(SarvamSpeechService, "transcribe_telephony_pcm", mock_stt),
    ):
        with client.websocket_connect("/api/exotel/ws/voicebot?sample-rate=8000") as ws:
            ws.send_json(
                {
                    "event": "start",
                    "stream_sid": "MZ_ERR",
                    "start": {"stream_sid": "MZ_ERR", "call_sid": "CA_ERR"},
                }
            )
            # Drain greeting media + mark
            assert ws.receive_json()["event"] == "media"
            mark = ws.receive_json()
            assert mark["event"] == "mark"
            ws.send_json({"event": "mark", "stream_sid": "MZ_ERR", "mark": {"name": mark["mark"]["name"]}})

            # Trigger STT error
            speech_b64 = base64.b64encode(_tone_pcm_frame()).decode("ascii")
            silence_b64 = base64.b64encode(_silence_pcm_frame()).decode("ascii")
            for _ in range(18):
                ws.send_json({"event": "media", "stream_sid": "MZ_ERR", "media": {"payload": speech_b64}})
            for _ in range(50):
                ws.send_json({"event": "media", "stream_sid": "MZ_ERR", "media": {"payload": silence_b64}})

            # Socket stays alive and still accepts DTMF '0' repeat cleanly
            ws.send_json({"event": "dtmf", "stream_sid": "MZ_ERR", "dtmf": {"digit": "0"}})
            assert ws.receive_json()["event"] == "media"
            assert ws.receive_json()["event"] == "mark"
            ws.send_json({"event": "stop", "stream_sid": "MZ_ERR"})
