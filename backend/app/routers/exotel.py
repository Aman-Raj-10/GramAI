from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket
from pydantic import BaseModel, Field

from app.security import require_local_or_token, require_webhook_token
from app.services.call_manager import get_call_manager
from app.services.exotel_service import get_exotel_service
from app.services.voicebot_bridge import run_exotel_voicebot

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/exotel", tags=["exotel-telephony"])


class OutboundCallRequest(BaseModel):
    to_number: str = Field(min_length=8, max_length=20, description="E.164 phone number, e.g. +919876543210")
    language: str = "hi"


async def _extract_request_data(request: Request) -> Dict[str, Any]:
    if request.method == "GET":
        return dict(request.query_params)
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            return await request.json()
        except Exception:
            return dict(request.query_params)
    if "form" in content_type:
        form = await request.form()
        return dict(form)
    # Fallback to query params
    return dict(request.query_params)


@router.get("/status")
def exotel_status():
    svc = get_exotel_service()
    return {
        "mode": svc.mode,
        "configured": svc.settings.exotel_configured,
        "exophone": svc.settings.exotel_exophone or None,
        "subdomain": svc.settings.exotel_subdomain,
        "webhooks": svc.webhook_urls(),
    }


@router.api_route("/passthru", methods=["GET", "POST"], dependencies=[Depends(require_webhook_token)])
async def exotel_passthru(request: Request):
    """
    Exotel Passthru / Voicebot applet webhook.
    Accepts GET query parameters or POST JSON/form data and initializes a GramAI call session.
    """
    svc = get_exotel_service()
    raw = await _extract_request_data(request)
    params = svc.parse_webhook_params(raw)
    logger.info("Exotel passthru received: CallSid=%s From=%s", params["call_sid"], params["caller"])

    manager = get_call_manager()
    session_id = params["call_sid"] or "exotel-test-session"
    turn = manager.start_session(
        language=svc.settings.exotel_default_language if svc.settings.exotel_default_language in ("hi", "gu", "en") else "hi",
        caller_number=params["caller"] or "unknown",
        channel="exotel",
        session_id=session_id,
    )

    return {
        "status": "OK",
        "telephony_mode": svc.mode,
        "call_sid": params["call_sid"],
        "stream_sid": params["stream_sid"],
        "session_id": turn.session_id,
        "prompt": turn.spoken_summary,
    }


@router.api_route("/gather", methods=["GET", "POST"], dependencies=[Depends(require_webhook_token)])
async def exotel_gather(request: Request):
    """
    Exotel DTMF / transcribed-utterance gather callback.
    Routes digits (1=Hindi, 2=Gujarati, 3=English) or speech text into CallSessionManager.
    """
    svc = get_exotel_service()
    raw = await _extract_request_data(request)
    params = svc.parse_webhook_params(raw)
    text = str(raw.get("SpeechResult") or raw.get("query") or raw.get("text") or "").strip()
    digits = params["digits"]
    session_id = params["call_sid"] or "exotel-test-session"

    manager = get_call_manager()
    user_input = text or (f"DTMF {digits}" if digits else "help")
    turn = await manager.process_turn(
        session_id=session_id,
        user_text=user_input,
        dtmf_digit=digits or None,
    )
    return {
        "status": "OK",
        "telephony_mode": svc.mode,
        "session_id": turn.session_id,
        "language": turn.language,
        "spoken_summary": turn.spoken_summary,
        "ai_mode": turn.ai_mode,
    }


@router.websocket("/ws/voicebot")
async def exotel_voicebot_ws(websocket: WebSocket):
    """
    Bidirectional Exotel AgentStream / Voicebot WebSocket bridge.
    Accepts query (?token=...) or header (X-Exotel-Token) authentication.
    """
    await run_exotel_voicebot(websocket)


@router.websocket("/ws/voicebot/{path_token}")
async def exotel_voicebot_ws_path_auth(websocket: WebSocket, path_token: str):
    """
    Path-token authenticated Exotel AgentStream / Voicebot WebSocket bridge.
    Required when Exotel strips query parameters during the WebSocket Upgrade handshake.
    """
    await run_exotel_voicebot(websocket, path_token=path_token)


@router.post("/outbound", dependencies=[Depends(require_local_or_token)])
async def trigger_outbound_call(payload: OutboundCallRequest):
    """
    Initiates a real outbound Exotel call ONLY when Exotel credentials are configured.
    Returns HTTP 503 with transparent explanation when running in SIMULATOR mode.
    """
    svc = get_exotel_service()
    if not svc.settings.exotel_configured:
        raise HTTPException(
            status_code=503,
            detail={
                "mode": "SIMULATOR",
                "placed": False,
                "message": (
                    "Exotel is not configured (missing EXOTEL_API_KEY / EXOTEL_API_TOKEN / "
                    "EXOTEL_ACCOUNT_SID / EXOTEL_EXOPHONE). No real phone call was placed. "
                    "Use the Interactive Phone Call Simulator tab to test the full voice flow."
                ),
            },
        )
    try:
        return await svc.initiate_outbound_call(
            to_number=payload.to_number,
            custom_field=f"lang={payload.language}",
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Exotel outbound call failed: {exc}")
