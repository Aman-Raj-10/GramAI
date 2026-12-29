from __future__ import annotations

import asyncio
import base64
import json
import logging
import math
import struct
import time
from typing import Any, Dict, List, Optional

from fastapi import WebSocket, WebSocketDisconnect

from app.config import get_settings
from app.models import LanguageCode
from app.services.call_manager import CallSessionManager, get_call_manager
from app.services.exotel_service import ExotelService, get_exotel_service
from app.services.sarvam_service import SarvamSpeechService, get_sarvam_service

logger = logging.getLogger(__name__)

# Exotel AgentStream / Voicebot protocol audio constraints
EXOTEL_BASE_FRAME_BYTES = 320  # 20 ms of 8 kHz, 16-bit mono PCM
SUPPORTED_SAMPLE_RATES = {8000, 16000, 24000}

# Natural turn-taking / VAD parameters
SPEECH_RMS_THRESHOLD = 450.0  # Int16 amplitude threshold for speech detection
SILENCE_COMMIT_MS = 950       # Natural pause duration before flushing utterance
MIN_SPEECH_MS = 280           # Ignore short clicks/pops
MAX_UTTERANCE_MS = 25000      # Safely below Sarvam REST STT 30-second cap
ECHO_TAIL_GUARD_SEC = 0.45    # Extra safety tail after playback mark

# Abuse / cost protection: cap simultaneous Exotel Voicebot WebSocket calls
MAX_CONCURRENT_VOICEBOT_SESSIONS = 5
_active_sessions_lock = asyncio.Lock()
_active_voicebot_sessions = 0

_DTMF_LANG_MAP: Dict[str, LanguageCode] = {"1": "hi", "2": "gu", "3": "en"}


def pcm_rms_int16(pcm_bytes: bytes) -> float:
    """Computes RMS energy for 16-bit little-endian mono PCM (no audioop needed on Python 3.14)."""
    n_samples = len(pcm_bytes) // 2
    if n_samples == 0:
        return 0.0
    total = 0.0
    for i in range(0, n_samples * 2, 2):
        (sample,) = struct.unpack_from("<h", pcm_bytes, i)
        total += sample * sample
    return math.sqrt(total / n_samples)


def pcm_duration_ms(num_bytes: int, sample_rate: int) -> float:
    bytes_per_ms = (sample_rate * 2) / 1000.0
    return num_bytes / bytes_per_ms if bytes_per_ms > 0 else 0.0


def chunk_pcm_for_exotel(pcm_bytes: bytes, sample_rate: int = 8000) -> List[bytes]:
    """
    Splits raw 16-bit mono PCM into ~100 ms chunks aligned strictly to multiples of 320 bytes
    as required by the Exotel AgentStream / Voicebot protocol.
    - 8 kHz  -> 1,600 bytes per chunk (100 ms)
    - 16 kHz -> 3,200 bytes per chunk (100 ms)
    - 24 kHz -> 4,800 bytes per chunk (100 ms)
    """
    if not pcm_bytes:
        return []
    raw_chunk_size = (sample_rate * 2) // 10
    chunk_size = max(EXOTEL_BASE_FRAME_BYTES, (raw_chunk_size // EXOTEL_BASE_FRAME_BYTES) * EXOTEL_BASE_FRAME_BYTES)
    chunks: List[bytes] = []
    for offset in range(0, len(pcm_bytes), chunk_size):
        chunk = pcm_bytes[offset : offset + chunk_size]
        rem = len(chunk) % EXOTEL_BASE_FRAME_BYTES
        if rem != 0:
            chunk = chunk + b"\x00" * (EXOTEL_BASE_FRAME_BYTES - rem)
        chunks.append(chunk)
    return chunks


class VoicebotSessionState:
    """Tracks per-call Exotel WebSocket streaming state, VAD buffer, and echo guard."""

    def __init__(self, default_language: LanguageCode = "hi", sample_rate: int = 8000) -> None:
        self.stream_sid: str = ""
        self.call_sid: str = ""
        self.caller: str = "unknown"
        self.called: str = ""
        self.language: LanguageCode = default_language
        self.sample_rate: int = sample_rate if sample_rate in SUPPORTED_SAMPLE_RATES else 8000

        # Inbound speech buffer & VAD state
        self.pcm_buffer: bytearray = bytearray()
        self.speech_ms: float = 0.0
        self.silence_ms: float = 0.0
        self.in_speech: bool = False

        # Outbound playback & echo protection state
        self.is_speaking: bool = False
        self.active_mark: Optional[str] = None
        self.speak_until_ts: float = 0.0
        self.last_spoken_text: str = ""
        self.turn_counter: int = 0
        self.closed: bool = False

    def reset_utterance(self) -> None:
        self.pcm_buffer.clear()
        self.speech_ms = 0.0
        self.silence_ms = 0.0
        self.in_speech = False

    def can_accept_audio(self) -> bool:
        """Echo guard: ignores caller-side frames while bot audio is actively playing or cooling down."""
        if self.is_speaking:
            if time.monotonic() >= self.speak_until_ts:
                # Safety expiry if Exotel did not return a mark event in time
                self.is_speaking = False
                self.active_mark = None
                return True
            return False
        return True

    def mark_playback_started(self, mark_name: str, pcm_len: int) -> None:
        dur_sec = pcm_duration_ms(pcm_len, self.sample_rate) / 1000.0
        self.is_speaking = True
        self.active_mark = mark_name
        self.speak_until_ts = time.monotonic() + dur_sec + ECHO_TAIL_GUARD_SEC
        self.reset_utterance()

    def mark_playback_finished(self, mark_name: str) -> None:
        if self.active_mark is None or mark_name == self.active_mark:
            self.is_speaking = False
            self.active_mark = None
            self.speak_until_ts = 0.0
            self.reset_utterance()

    def push_media(self, pcm_bytes: bytes) -> Optional[bytes]:
        """
        Appends an inbound PCM frame and runs energy-based VAD.
        Returns the full utterance PCM bytes when a natural pause (or max length) finishes the turn.
        """
        if not pcm_bytes or not self.can_accept_audio():
            return None

        dur = pcm_duration_ms(len(pcm_bytes), self.sample_rate)
        energy = pcm_rms_int16(pcm_bytes)

        if energy >= SPEECH_RMS_THRESHOLD:
            self.in_speech = True
            self.speech_ms += dur
            self.silence_ms = 0.0
            self.pcm_buffer.extend(pcm_bytes)
        elif self.in_speech:
            self.silence_ms += dur
            self.pcm_buffer.extend(pcm_bytes)

        if self.in_speech and (
            self.silence_ms >= SILENCE_COMMIT_MS or self.speech_ms + self.silence_ms >= MAX_UTTERANCE_MS
        ):
            ready = bytes(self.pcm_buffer)
            had_enough_speech = self.speech_ms >= MIN_SPEECH_MS
            self.reset_utterance()
            return ready if had_enough_speech else None
        return None


async def _send_pcm_and_mark(
    websocket: WebSocket,
    state: VoicebotSessionState,
    pcm_bytes: bytes,
    spoken_text: str,
) -> int:
    """Streams base64-encoded PCM chunks to Exotel followed by a mark event for echo guard release."""
    if not state.stream_sid or not pcm_bytes:
        return 0
    state.turn_counter += 1
    mark_name = f"gramai_turn_{state.turn_counter}_end"
    state.last_spoken_text = spoken_text
    state.mark_playback_started(mark_name, len(pcm_bytes))

    chunks = chunk_pcm_for_exotel(pcm_bytes, sample_rate=state.sample_rate)
    for chunk in chunks:
        await websocket.send_json(
            {
                "event": "media",
                "stream_sid": state.stream_sid,
                "media": {"payload": base64.b64encode(chunk).decode("ascii")},
            }
        )
    await websocket.send_json(
        {
            "event": "mark",
            "stream_sid": state.stream_sid,
            "mark": {"name": mark_name},
        }
    )
    logger.info(
        "Voicebot outbound audio sent: stream=%s turn=%s pcm_bytes=%s chunks=%s rate=%s",
        state.stream_sid,
        state.turn_counter,
        len(pcm_bytes),
        len(chunks),
        state.sample_rate,
    )
    return len(chunks)


async def _synthesize_and_send(
    websocket: WebSocket,
    state: VoicebotSessionState,
    sarvam: SarvamSpeechService,
    text: str,
) -> None:
    if not text or not state.stream_sid:
        return
    if not sarvam.settings.sarvam_configured:
        logger.warning("Sarvam TTS not configured; skipping outbound audio for stream=%s", state.stream_sid)
        return
    try:
        pcm = await sarvam.synthesize_telephony_pcm(
            text=text,
            language=state.language,
            sample_rate=state.sample_rate,
        )
        if pcm:
            await _send_pcm_and_mark(websocket, state, pcm, text)
        else:
            logger.warning("Voicebot TTS returned empty PCM (stream=%s lang=%s)", state.stream_sid, state.language)
    except Exception as exc:
        logger.warning("Voicebot TTS error (stream=%s): %s", state.stream_sid, exc)
        state.is_speaking = False
        state.active_mark = None


def _parse_start_event(payload: Dict[str, Any], state: VoicebotSessionState) -> None:
    start = payload.get("start") or {}
    state.stream_sid = str(start.get("stream_sid") or payload.get("stream_sid") or state.stream_sid)
    state.call_sid = str(start.get("call_sid") or state.call_sid or state.stream_sid)
    state.caller = str(start.get("from") or state.caller)
    state.called = str(start.get("to") or state.called)

    media_fmt = start.get("media_format") or {}
    raw_rate = media_fmt.get("sample_rate")
    if raw_rate is not None:
        try:
            rate_int = int(raw_rate)
            if rate_int in SUPPORTED_SAMPLE_RATES:
                state.sample_rate = rate_int
        except (TypeError, ValueError):
            pass

    custom = start.get("custom_parameters") or {}
    custom_lang = str(custom.get("lang") or custom.get("language") or "").lower()
    if custom_lang in ("hi", "gu", "en"):
        state.language = custom_lang  # type: ignore[assignment]


async def run_exotel_voicebot(
    websocket: WebSocket,
    call_manager: Optional[CallSessionManager] = None,
    sarvam: Optional[SarvamSpeechService] = None,
    exotel: Optional[ExotelService] = None,
    path_token: Optional[str] = None,
) -> None:
    """
    Handles the bidirectional Exotel Voicebot / AgentStream WebSocket lifecycle:
    connected -> start -> media / dtmf / mark -> stop (or disconnect).
    """
    settings = get_settings()
    exotel_svc = exotel or get_exotel_service()
    sarvam_svc = sarvam or get_sarvam_service()
    manager = call_manager or get_call_manager()

    # Authenticate before accepting WebSocket (supports path token, query param, or header)
    provided_token = (
        path_token
        or websocket.query_params.get("token")
        or websocket.headers.get("x-exotel-token")
    )
    if not exotel_svc.verify_webhook_token(provided_token):
        logger.warning("Rejected unauthorized Exotel Voicebot WebSocket connection")
        await websocket.close(code=1008, reason="Unauthorized Exotel webhook token")
        return

    if not settings.exotel_webhook_token.strip():
        logger.warning("EXOTEL_WEBHOOK_TOKEN is unset; /api/exotel/ws/voicebot is running without token auth.")

    global _active_voicebot_sessions
    async with _active_sessions_lock:
        if _active_voicebot_sessions >= MAX_CONCURRENT_VOICEBOT_SESSIONS:
            logger.warning(
                "Rejecting Voicebot WebSocket: concurrent session limit (%s) reached",
                MAX_CONCURRENT_VOICEBOT_SESSIONS,
            )
            await websocket.close(code=1013, reason="Too many concurrent Voicebot sessions")
            return
        _active_voicebot_sessions += 1

    session_counted = True
    await websocket.accept()

    query_rate = websocket.query_params.get("sample-rate") or websocket.query_params.get("sample_rate")
    initial_rate = settings.exotel_ws_sample_rate or 8000
    if query_rate:
        try:
            parsed_rate = int(query_rate)
            if parsed_rate in SUPPORTED_SAMPLE_RATES:
                initial_rate = parsed_rate
        except ValueError:
            pass

    default_lang = settings.exotel_default_language.lower()
    if default_lang not in ("hi", "gu", "en"):
        default_lang = "hi"

    state = VoicebotSessionState(default_language=default_lang, sample_rate=initial_rate)  # type: ignore[arg-type]

    try:
        while True:
            raw_text = await websocket.receive_text()
            try:
                data: Dict[str, Any] = json.loads(raw_text)
            except json.JSONDecodeError:
                logger.warning("Voicebot received invalid JSON payload")
                continue

            event = str(data.get("event") or "").lower()

            if event == "connected":
                logger.info("Exotel Voicebot WebSocket connected (rate=%s Hz)", state.sample_rate)

            elif event == "start":
                _parse_start_event(data, state)
                session_id = state.call_sid or state.stream_sid or "exotel-ws-session"
                greeting_turn = manager.start_session(
                    language=state.language,
                    caller_number=state.caller,
                    channel="exotel",
                    session_id=session_id,
                )
                logger.info(
                    "Exotel Voicebot start: call_sid=%s stream_sid=%s rate=%s lang=%s",
                    state.call_sid,
                    state.stream_sid,
                    state.sample_rate,
                    state.language,
                )
                await _synthesize_and_send(websocket, state, sarvam_svc, greeting_turn.spoken_summary)

            elif event == "media":
                media = data.get("media") or {}
                b64_payload = media.get("payload") or ""
                if not b64_payload:
                    continue
                try:
                    pcm_frame = base64.b64decode(b64_payload)
                except Exception:
                    continue

                utterance_pcm = state.push_media(pcm_frame)
                if not utterance_pcm:
                    continue

                # Transcribe caller utterance via Sarvam STT
                if not sarvam_svc.settings.sarvam_configured:
                    logger.warning("Sarvam STT not configured; ignoring utterance")
                    continue
                try:
                    stt_res = await sarvam_svc.transcribe_telephony_pcm(
                        pcm_bytes=utterance_pcm,
                        language=state.language,
                        sample_rate=state.sample_rate,
                    )
                    transcript = (stt_res.get("transcript") or "").strip()
                    logger.info(
                        "Voicebot STT completed: call=%s pcm_bytes=%s transcript_chars=%s lang=%s",
                        state.call_sid,
                        len(utterance_pcm),
                        len(transcript),
                        state.language,
                    )
                except Exception as exc:
                    logger.warning("Voicebot STT error (call=%s): %s", state.call_sid, exc)
                    continue

                if not transcript:
                    continue

                # Pass through existing Gemini + RAG + Eligibility engine
                try:
                    session_id = state.call_sid or state.stream_sid or "exotel-ws-session"
                    turn = await manager.process_turn(
                        session_id=session_id,
                        user_text=transcript,
                    )
                    state.language = turn.language
                    logger.info(
                        "Voicebot AI turn completed: call=%s ai_mode=%s intent=%s reply_chars=%s lang=%s",
                        state.call_sid,
                        turn.ai_mode,
                        turn.detected_intent,
                        len(turn.spoken_summary or ""),
                        turn.language,
                    )
                    await _synthesize_and_send(websocket, state, sarvam_svc, turn.spoken_summary)
                except Exception as exc:
                    logger.warning("Voicebot turn error (call=%s): %s", state.call_sid, exc)

            elif event == "dtmf":
                dtmf = data.get("dtmf") or {}
                digit = str(dtmf.get("digit") or "").strip()
                if digit == "0" and state.last_spoken_text:
                    await _synthesize_and_send(websocket, state, sarvam_svc, state.last_spoken_text)
                elif digit in _DTMF_LANG_MAP:
                    state.language = _DTMF_LANG_MAP[digit]
                    session_id = state.call_sid or state.stream_sid or "exotel-ws-session"
                    turn = await manager.process_turn(
                        session_id=session_id,
                        user_text=digit,
                        dtmf_digit=digit,
                    )
                    await _synthesize_and_send(websocket, state, sarvam_svc, turn.spoken_summary)

            elif event == "mark":
                mark = data.get("mark") or {}
                mark_name = str(mark.get("name") or "")
                state.mark_playback_finished(mark_name)

            elif event == "stop":
                logger.info("Exotel Voicebot stop received: call_sid=%s stream_sid=%s", state.call_sid, state.stream_sid)
                break

    except WebSocketDisconnect:
        logger.info("Exotel Voicebot disconnected: call_sid=%s stream_sid=%s", state.call_sid, state.stream_sid)
    except Exception as exc:
        logger.exception("Unexpected Exotel Voicebot error: %s", exc)
    finally:
        state.closed = True
        state.reset_utterance()
        state.is_speaking = False
        state.active_mark = None
        if session_counted:
            async with _active_sessions_lock:
                _active_voicebot_sessions = max(0, _active_voicebot_sessions - 1)
                remaining = _active_voicebot_sessions
            logger.info("Exotel Voicebot session cleaned up: stream=%s active=%s", state.stream_sid, remaining)
