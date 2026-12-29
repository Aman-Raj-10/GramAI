from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.models import (
    AssistantTurnResponse,
    CallProfileUpdateRequest,
    CallStartRequest,
    CallTurnRequest,
)
from app.security import require_demo_call_or_token
from app.services.call_manager import SessionLimitError, TurnLimitError, get_call_manager

router = APIRouter(
    prefix="/api/call",
    tags=["call-simulator"],
    dependencies=[Depends(require_demo_call_or_token)],
)


@router.post("/start", response_model=AssistantTurnResponse)
def start_call(payload: CallStartRequest):
    manager = get_call_manager()
    try:
        return manager.start_session(
            language=payload.language,
            caller_number=payload.caller_number,
            channel=payload.channel,
        )
    except SessionLimitError as exc:
        raise HTTPException(status_code=429, detail=str(exc))


@router.post("/turn", response_model=AssistantTurnResponse)
async def call_turn(payload: CallTurnRequest):
    manager = get_call_manager()
    try:
        return await manager.process_turn(
            session_id=payload.session_id,
            user_text=payload.user_text,
            dtmf_digit=payload.dtmf_digit,
            language_override=payload.language,
        )
    except (SessionLimitError, TurnLimitError) as exc:
        raise HTTPException(status_code=429, detail=str(exc))


@router.post("/profile")
def update_call_profile(payload: CallProfileUpdateRequest):
    manager = get_call_manager()
    try:
        updated = manager.update_profile(payload.session_id, payload.profile)
        return {"session_id": payload.session_id, "profile": updated}
    except KeyError:
        raise HTTPException(status_code=404, detail="Call session not found")


@router.get("/{session_id}")
def get_call_summary(session_id: str):
    manager = get_call_manager()
    session = manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Call session not found")
    return {
        "session_id": session.session_id,
        "language": session.language,
        "caller_number": session.caller_number,
        "channel": session.channel,
        "created_at": session.created_at,
        "profile": session.profile.model_dump(exclude_none=True),
        "transcript": session.transcript,
    }
