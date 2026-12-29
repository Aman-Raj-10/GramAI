from __future__ import annotations

import hmac
import logging
from typing import Any, Dict, Literal, Optional
from urllib.parse import urlparse

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

TelephonyMode = Literal["LIVE_EXOTEL", "SIMULATOR"]


class ExotelService:
    """
    Real Exotel Telephony adapter for:
    - Parsing Passthru / Voicebot applet webhook payloads (GET query or POST JSON/form)
    - Initiating real outbound voice calls via Exotel REST API when credentials are configured
    - Building cluster-correct Flow URLs (Mumbai: https://my.mum1.exotel.com)
    - Constant-time webhook/WebSocket token validation

    When Exotel env vars are missing, explicitly reports SIMULATOR mode and never pretends
    a real PSTN phone call was placed.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def mode(self) -> TelephonyMode:
        return "LIVE_EXOTEL" if self.settings.exotel_configured else "SIMULATOR"

    def verify_webhook_token(self, provided_token: Optional[str]) -> bool:
        """
        Validates EXOTEL_WEBHOOK_TOKEN using constant-time comparison when configured.
        If EXOTEL_WEBHOOK_TOKEN is blank, returns True (local dev/unauthenticated mode).
        """
        expected = self.settings.exotel_webhook_token.strip()
        if not expected:
            return True
        if not provided_token:
            return False
        return hmac.compare_digest(provided_token.strip(), expected)

    @staticmethod
    def parse_webhook_params(raw_data: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "call_sid": raw_data.get("CallSid") or raw_data.get("call_sid") or "",
            "stream_sid": raw_data.get("StreamSid") or raw_data.get("stream_sid") or "",
            "caller": raw_data.get("From") or raw_data.get("CallFrom") or "",
            "called": raw_data.get("To") or raw_data.get("CallTo") or "",
            "direction": raw_data.get("Direction") or "inbound",
            "digits": str(raw_data.get("digits") or raw_data.get("Digits") or "").strip('"'),
            "account_sid": raw_data.get("AccountSid") or "",
            "stream_url": raw_data.get("StreamUrl") or "",
        }

    def build_flow_url(self) -> Optional[str]:
        app_id = self.settings.exotel_flow_app_id.strip()
        sid = self.settings.exotel_account_sid.strip()
        if not (app_id and sid):
            return None
        base = self.settings.exotel_flow_base_url.strip().rstrip("/") or "https://my.mum1.exotel.com"
        return f"{base}/{sid}/exoml/start_voice/{app_id}"

    def webhook_urls(self) -> Dict[str, Optional[str]]:
        base = self.settings.public_webhook_base_url.strip().rstrip("/")
        auth_note = (
            "Append &token=<EXOTEL_WEBHOOK_TOKEN> (never commit or share the token)."
            if self.settings.exotel_webhook_token.strip()
            else "Recommended: set EXOTEL_WEBHOOK_TOKEN before exposing publicly."
        )
        if not base:
            return {
                "passthru_url": None,
                "gather_url": None,
                "voicebot_ws_url": None,
                "auth_required": bool(self.settings.exotel_webhook_token.strip()),
                "note": f"Set PUBLIC_WEBHOOK_BASE_URL (e.g. your ngrok HTTPS URL) to configure Exotel applets. {auth_note}",
            }
        parsed = urlparse(base)
        ws_scheme = "wss" if parsed.scheme == "https" else "ws"
        host = parsed.netloc or parsed.path
        rate = self.settings.exotel_ws_sample_rate or 8000
        return {
            "passthru_url": f"{base}/api/exotel/passthru",
            "gather_url": f"{base}/api/exotel/gather",
            "voicebot_ws_url": f"{ws_scheme}://{host}/api/exotel/ws/voicebot/<YOUR_EXOTEL_WEBHOOK_TOKEN>",
            "voicebot_ws_query_url": f"{ws_scheme}://{host}/api/exotel/ws/voicebot?sample-rate={rate}",
            "auth_required": bool(self.settings.exotel_webhook_token.strip()),
            "note": f"Use path-token Voicebot URL in Exotel Flow Builder (default {rate} Hz, auto-negotiated from start event). {auth_note}",
        }

    async def initiate_outbound_call(self, to_number: str, custom_field: str = "") -> Dict[str, Any]:
        if not self.settings.exotel_configured:
            return {
                "mode": "SIMULATOR",
                "placed": False,
                "reason": (
                    "Exotel credentials (EXOTEL_API_KEY, EXOTEL_API_TOKEN, EXOTEL_ACCOUNT_SID, EXOTEL_EXOPHONE) "
                    "are not configured in environment variables. Use the Interactive Phone Call Simulator instead."
                ),
            }

        s = self.settings
        endpoint = f"https://{s.exotel_subdomain.strip()}/v1/Accounts/{s.exotel_account_sid.strip()}/Calls/connect.json"
        form_data: Dict[str, str] = {
            "From": to_number.strip(),
            "CallerId": s.exotel_exophone.strip(),
        }
        flow_url = self.build_flow_url()
        if flow_url:
            form_data["Url"] = flow_url
        if custom_field:
            form_data["CustomField"] = custom_field

        async with httpx.AsyncClient(
            timeout=20.0,
            auth=(s.exotel_api_key.strip(), s.exotel_api_token.strip()),
        ) as client:
            resp = await client.post(endpoint, data=form_data)
            resp.raise_for_status()
            body = resp.json()
            return {
                "mode": "LIVE_EXOTEL",
                "placed": True,
                "call_sid": body.get("Call", {}).get("Sid"),
                "status": body.get("Call", {}).get("Status"),
                "flow_url": flow_url,
                "raw": body,
            }


_exotel_instance: Optional[ExotelService] = None


def get_exotel_service() -> ExotelService:
    global _exotel_instance
    if _exotel_instance is None:
        _exotel_instance = ExotelService()
    return _exotel_instance
