from __future__ import annotations

import logging
from typing import Any, Dict, Literal, Optional

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

TelephonyMode = Literal["LIVE_EXOTEL", "SIMULATOR"]


class ExotelService:
    """
    Real Exotel Telephony adapter for:
    - Parsing Passthru / Voicebot applet webhook payloads (GET query or POST JSON/form)
    - Initiating real outbound voice calls via Exotel REST API when credentials are configured

    When Exotel env vars are missing, explicitly reports SIMULATOR mode and never pretends
    a real PSTN phone call was placed.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def mode(self) -> TelephonyMode:
        return "LIVE_EXOTEL" if self.settings.exotel_configured else "SIMULATOR"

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

    def webhook_urls(self) -> Dict[str, Optional[str]]:
        base = self.settings.public_webhook_base_url.rstrip("/")
        if not base:
            return {
                "passthru_url": None,
                "gather_url": None,
                "note": "Set PUBLIC_WEBHOOK_BASE_URL (e.g. your ngrok or deployed HTTPS URL) to configure Exotel applets.",
            }
        return {
            "passthru_url": f"{base}/api/exotel/passthru",
            "gather_url": f"{base}/api/exotel/gather",
            "note": "Paste these HTTPS URLs into your Exotel Flow Builder Passthru / Voicebot applets.",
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
        endpoint = f"https://{s.exotel_subdomain}/v1/Accounts/{s.exotel_account_sid}/Calls/connect.json"
        form_data: Dict[str, str] = {
            "From": to_number.strip(),
            "CallerId": s.exotel_exophone.strip(),
        }
        if s.exotel_flow_app_id.strip():
            form_data["Url"] = f"http://my.exotel.com/{s.exotel_account_sid}/exoml/start_voice/{s.exotel_flow_app_id.strip()}"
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
                "raw": body,
            }


_exotel_instance: Optional[ExotelService] = None


def get_exotel_service() -> ExotelService:
    global _exotel_instance
    if _exotel_instance is None:
        _exotel_instance = ExotelService()
    return _exotel_instance
