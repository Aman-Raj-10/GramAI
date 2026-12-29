from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.config import get_settings

from app.models import (
    AssistantTurnResponse,
    LanguageCode,
    OfficialSource,
    Scheme,
    UserProfile,
)
from app.services.eligibility_engine import EligibilityEngine, get_eligibility_engine
from app.services.exotel_service import ExotelService, get_exotel_service
from app.services.gemini_service import GeminiService, get_gemini_service
from app.services.knowledge_base import KnowledgeBase, get_knowledge_base
from app.services.rag_engine import HybridRAGEngine, get_rag_engine
from app.services.voice_service import BhashiniVoiceService, get_voice_service


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _detect_language(text: str, current: LanguageCode) -> LanguageCode:
    if re.search(r"[\u0A80-\u0AFF]", text):
        return "gu"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    lower = text.lower()
    if any(k in lower for k in ["in gujarati", "gujarati"]):
        return "gu"
    if any(k in lower for k in ["in hindi", "hindi"]):
        return "hi"
    if any(k in lower for k in ["in english", "english"]):
        return "en"
    return current


def _extract_profile_updates(text: str, existing: UserProfile) -> UserProfile:
    """Lightweight deterministic entity extraction from multilingual phone utterances."""
    updates: Dict[str, Any] = {}
    low = text.lower()

    # State
    if any(w in low for w in ["gujarat", "ગુજરાત", "गुजरात", "ahmedabad", "rajkot", "surat", "anand", "vadodara"]):
        updates["state"] = "Gujarat"
    elif any(w in low for w in ["maharashtra", "महाराष्ट्र"]):
        updates["state"] = "Maharashtra"
    elif any(w in low for w in ["uttar pradesh", "उत्तर प्रदेश"]):
        updates["state"] = "Uttar Pradesh"
    elif any(w in low for w in ["rajasthan", "राजस्थान"]):
        updates["state"] = "Rajasthan"
    elif any(w in low for w in ["madhya pradesh", "मध्य प्रदेश"]):
        updates["state"] = "Madhya Pradesh"

    # Age extraction (e.g. "age 35", "35 years", "72 साल", "45 વર્ષ")
    age_match = re.search(r"(?:age|उम्र|आयु|ઉંમર)\s*(?:is|है|છે)?\s*(\d{1,3})", low)
    if not age_match:
        age_match = re.search(r"(\d{1,3})\s*(?:years old|year old|yrs|years|साल|वर्ष|વર્ષ)", low)
    if age_match:
        age = int(age_match.group(1))
        if 1 <= age <= 120:
            updates["age"] = age

    # Land area extraction (hectares or acres -> hectares)
    hec_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:hectare|hectares|ha|हेक्टेयर|હેક્ટર)", low)
    if hec_match:
        updates["land_hectares"] = float(hec_match.group(1))
        updates["owns_land"] = True
        updates["is_farmer"] = True
    else:
        acre_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:acre|acres|एकड़|એકર)", low)
        if acre_match:
            updates["land_hectares"] = round(float(acre_match.group(1)) * 0.4047, 2)
            updates["owns_land"] = True
            updates["is_farmer"] = True

    # Farmer / land clues
    if any(w in low for w in ["farmer", "kisan", "khedut", "crop", "farming", "किसान", "खेत", "खेती", "फसल", "ખેડૂત", "ખેતી", "પાક"]):
        updates["is_farmer"] = True
    if any(w in low for w in ["own land", "my land", "landowner", "7/12", "जमीन है", "मेरी जमीन", "મારી જમીન", "જમીન છે"]):
        updates["owns_land"] = True
        updates["is_farmer"] = True

    # Rural
    if any(w in low for w in ["village", "rural", "gram", "gaon", "गांव", "ग्रामीण", "ગામ", "ગ્રામીણ"]):
        updates["is_rural"] = True

    # Gender clues
    if any(w in low for w in ["woman", "female", "wife", "mother", "महिला", "औरत", "મહિલા", "સ્ત્રી"]):
        updates["gender"] = "female"
    elif any(w in low for w in ["i am a man", "male", "पुरुष", "પુરુષ"]):
        updates["gender"] = "male"

    # Tax / govt employee clues
    if any(w in low for w in ["no tax", "don't pay tax", "not tax", "आयकर नहीं", "टैक्स नहीं", "ટેક્સ નથી", "આવકવેરો નથી"]):
        updates["is_income_tax_payer"] = False
    elif any(w in low for w in ["pay income tax", "income tax payer", "आयकर भरता", "આવકવેરો ભરું"]):
        updates["is_income_tax_payer"] = True

    if any(w in low for w in ["not govt", "no government job", "सरकारी नौकरी नहीं", "સરકારી નોકરી નથી"]):
        updates["is_govt_employee"] = False

    # Housing / LPG / BPL / Manual work
    if any(w in low for w in ["kutcha", "kaccha", "houseless", "no house", "कच्चा मकान", "बेघर", "કાચું મકાન", "ઘર નથી"]):
        updates["is_kutcha_or_houseless"] = True
        updates["is_rural"] = True
    if any(w in low for w in ["no gas", "no lpg", "without lpg", "गैस नहीं", "ગેસ નથી"]):
        updates["is_existing_lpg_household"] = False
    if any(w in low for w in ["bpl", "poor", "ration card", "गरीब", "बीपीएल", "ગરીબ", "BPL"]):
        updates["is_bpl_or_secc_deprived"] = True
    if any(w in low for w in ["manual work", "mgnrega", "job card", "मजदूरी", "मनरेगा", "મજૂરી", "મનરેગા"]):
        updates["willing_manual_work"] = True
        updates["is_rural"] = True
    if any(w in low for w in ["borewell", "well", "water source", "बोरवेल", "कुआं", "બોરવેલ", "કૂવો"]):
        updates["has_water_source"] = True

    if not updates:
        return existing
    merged = existing.model_dump()
    merged.update(updates)
    return UserProfile.model_validate(merged)


def _quick_options(lang: LanguageCode) -> List[str]:
    if lang == "hi":
        return [
            "पीएम-किसान योजना की जानकारी दें",
            "मेरी 1.5 हेक्टेयर जमीन गुजरात में है, उम्र 35 है",
            "फसल बीमा (PMFBY) कैसे मिलेगा?",
            "सोलर पंप सब्सिडी (PM-KUSUM)",
            "आयुष्मान भारत कार्ड कैसे बनेगा?",
        ]
    if lang == "gu":
        return [
            "PM-KISAN યોજનાની માહિતી આપો",
            "ગુજરાતમાં 1.5 હેક્ટર જમીન છે, ઉંમર 35",
            "પાક વીમો (PMFBY) કેવી રીતે મળે?",
            "આઈ-ખેડૂત ટ્રેક્ટર અને વાડ સબસિડી",
            "આયુષ્માન ભારત કાર્ડ કેવી રીતે બને?",
        ]
    return [
        "Tell me about PM-KISAN",
        "I am a 35-year-old farmer in Gujarat with 1.5 hectares",
        "How do I get crop insurance (PMFBY)?",
        "Solar pump subsidy (PM-KUSUM)",
        "Am I eligible for Ayushman Bharat PM-JAY?",
    ]


def _greeting(lang: LanguageCode) -> str:
    if lang == "hi":
        return (
            "नमस्ते! ग्राम-एआई (GramAI) किसान सहायता कॉल में आपका स्वागत है। "
            "आप अपनी भाषा में सरकारी योजनाओं, पात्रता, जरूरी दस्तावेजों और हेल्पलाइन के बारे में पूछ सकते हैं। "
            "भाषा बदलने के लिए दबाएं: 1 हिंदी, 2 गुजराती, 3 अंग्रेजी।"
        )
    if lang == "gu":
        return (
            "નમસ્તે! ગ્રામ-એઆઈ (GramAI) ખેડૂત સહાય કોલમાં આપનું સ્વાગત છે. "
            "તમે સરકારી યોજનાઓ, પાત્રતા, જરૂરી દસ્તાવેજો અને હેલ્પલાઇન વિશે પૂછી શકો છો. "
            "ભાષા બદલવા દબાવો: 1 હિન્દી, 2 ગુજરાતી, 3 અંગ્રેજી."
        )
    return (
        "Namaste! Welcome to GramAI Citizen & Farmer Voice Assistant. "
        "Ask about government schemes, eligibility rules, required documents, and official helplines. "
        "Press 1 for Hindi, 2 for Gujarati, or 3 for English."
    )


@dataclass
class CallSession:
    session_id: str
    language: LanguageCode
    caller_number: str
    channel: str
    profile: UserProfile = field(default_factory=UserProfile)
    transcript: List[Dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=_now_iso)
    last_activity_ts: float = field(default_factory=time.monotonic)


class SessionLimitError(Exception):
    """Raised when the maximum number of concurrent in-memory call sessions is reached."""


class TurnLimitError(Exception):
    """Raised when a call session exceeds the configured maximum number of user turns."""


class CallSessionManager:
    """Shared phone call state machine for both the Web Simulator and Exotel webhooks."""

    def __init__(
        self,
        kb: Optional[KnowledgeBase] = None,
        rag: Optional[HybridRAGEngine] = None,
        elig: Optional[EligibilityEngine] = None,
        gemini: Optional[GeminiService] = None,
        voice: Optional[BhashiniVoiceService] = None,
        exotel: Optional[ExotelService] = None,
    ) -> None:
        self.kb = kb or get_knowledge_base()
        self.rag = rag or get_rag_engine()
        self.elig = elig or get_eligibility_engine()
        self.gemini = gemini or get_gemini_service()
        self.voice = voice or get_voice_service()
        self.exotel = exotel or get_exotel_service()
        self._sessions: Dict[str, CallSession] = {}

    def _prune_expired_sessions(self) -> None:
        ttl = get_settings().session_ttl_seconds
        if ttl <= 0:
            return
        now = time.monotonic()
        expired = [sid for sid, sess in self._sessions.items() if now - sess.last_activity_ts > ttl]
        for sid in expired:
            self._sessions.pop(sid, None)

    def start_session(
        self,
        language: LanguageCode = "hi",
        caller_number: str = "+91-SIMULATOR",
        channel: str = "simulator",
        session_id: Optional[str] = None,
    ) -> AssistantTurnResponse:
        self._prune_expired_sessions()
        settings = get_settings()
        sid = session_id or f"call-{uuid.uuid4().hex[:10]}"
        if sid not in self._sessions and len(self._sessions) >= settings.max_call_sessions:
            raise SessionLimitError(
                f"Maximum active call sessions ({settings.max_call_sessions}) reached. Please try again later."
            )
        session = CallSession(
            session_id=sid,
            language=language,
            caller_number=caller_number,
            channel=channel,
        )
        greeting = _greeting(language)
        session.transcript.append({"role": "assistant", "text": greeting, "timestamp": _now_iso()})
        self._sessions[sid] = session

        return AssistantTurnResponse(
            session_id=sid,
            language=language,
            ai_mode=self.gemini.mode,
            voice_mode=self.voice.mode,
            telephony_mode=self.exotel.mode,
            reply_text=greeting,
            spoken_summary=greeting,
            detected_intent="greeting",
            recommended_schemes=[],
            eligibility_results=[],
            extracted_profile=session.profile.model_dump(exclude_none=True),
            quick_options=_quick_options(language),
            sources=[],
            timestamp=_now_iso(),
        )

    def get_session(self, session_id: str) -> Optional[CallSession]:
        self._prune_expired_sessions()
        return self._sessions.get(session_id)

    def update_profile(self, session_id: str, profile: UserProfile) -> Dict[str, Any]:
        session = self.get_session(session_id)
        if not session:
            raise KeyError("Call session not found")
        session.profile = profile
        session.last_activity_ts = time.monotonic()
        return session.profile.model_dump(exclude_none=True)

    async def process_turn(
        self,
        session_id: str,
        user_text: str,
        dtmf_digit: Optional[str] = None,
        language_override: Optional[LanguageCode] = None,
    ) -> AssistantTurnResponse:
        self._prune_expired_sessions()
        settings = get_settings()
        session = self._sessions.get(session_id)
        if not session:
            # Gracefully auto-create if invoked directly from an Exotel callback
            if len(self._sessions) >= settings.max_call_sessions:
                raise SessionLimitError(
                    f"Maximum active call sessions ({settings.max_call_sessions}) reached. Please try again later."
                )
            self.start_session(language=language_override or "hi", session_id=session_id, channel="exotel")
            session = self._sessions[session_id]

        user_turns = sum(1 for item in session.transcript if item.get("role") == "user")
        if user_turns >= settings.max_turns_per_session:
            raise TurnLimitError(
                f"Maximum turns ({settings.max_turns_per_session}) reached for this session. Please start a new call."
            )
        session.last_activity_ts = time.monotonic()

        # Handle DTMF language switch shortcuts (like a real IVR call)
        dtmf_map: Dict[str, LanguageCode] = {"1": "hi", "2": "gu", "3": "en"}
        if dtmf_digit in dtmf_map:
            session.language = dtmf_map[dtmf_digit]
            greeting = _greeting(session.language)
            session.transcript.append({"role": "user", "text": f"[DTMF {dtmf_digit}]", "timestamp": _now_iso()})
            session.transcript.append({"role": "assistant", "text": greeting, "timestamp": _now_iso()})
            return AssistantTurnResponse(
                session_id=session.session_id,
                language=session.language,
                ai_mode=self.gemini.mode,
                voice_mode=self.voice.mode,
                telephony_mode=self.exotel.mode,
                reply_text=greeting,
                spoken_summary=greeting,
                detected_intent="language_switch",
                extracted_profile=session.profile.model_dump(exclude_none=True),
                quick_options=_quick_options(session.language),
                timestamp=_now_iso(),
            )

        if language_override:
            session.language = language_override
        else:
            session.language = _detect_language(user_text, session.language)

        session.profile = _extract_profile_updates(user_text, session.profile)
        session.transcript.append({"role": "user", "text": user_text, "timestamp": _now_iso()})

        chunks = self.rag.search(
            query=user_text,
            language=session.language,
            top_k=3,
            state=session.profile.state,
        )

        # If query is purely profile info (e.g. "I am a 35 year old farmer in Gujarat"), evaluate all
        is_profile_only = any(
            k in user_text.lower()
            for k in ["eligible", "पात्र", "પાત્ર", "my land", "i am a", "मेरी जमीन", "મારી જમીન", "hectare", "हेक्टेयर", "હેક્ટર"]
        )
        if not chunks and session.profile.model_dump(exclude_none=True):
            eval_results = self.elig.evaluate_all(session.profile, language=session.language)
            top_ids = [r.scheme_id for r in eval_results[:3] if r.status in ("eligible", "likely_eligible")]
            schemes = [s for sid in top_ids if (s := self.kb.get(sid)) is not None]
            chunks = []
            for s in schemes:
                chunks = self.rag.search(s.short_name, language=session.language, top_k=1) + chunks
            chunks = chunks[:3]
            intent = "eligibility_screening"
        elif is_profile_only and session.profile.model_dump(exclude_none=True):
            eval_results = self.elig.evaluate_all(session.profile, language=session.language)
            scheme_ids = [c.scheme_id for c in chunks]
            top_elig_ids = [r.scheme_id for r in eval_results[:3] if r.status in ("eligible", "likely_eligible")]
            merged_ids = list(dict.fromkeys(scheme_ids + top_elig_ids))[:4]
            schemes = [s for sid in merged_ids if (s := self.kb.get(sid)) is not None]
            eval_results = [r for r in eval_results if r.scheme_id in merged_ids]
            intent = "eligibility_screening"
        else:
            schemes = [s for c in chunks if (s := self.kb.get(c.scheme_id)) is not None]
            eval_results = self.elig.evaluate_all(
                session.profile,
                language=session.language,
                scheme_ids=[s.id for s in schemes],
            ) if schemes else []
            intent = "scheme_info" if schemes else "clarification"

        reply_text, spoken_summary, ai_mode = await self.gemini.generate_grounded_reply(
            user_text=user_text,
            language=session.language,
            schemes=schemes,
            chunks=chunks,
            eligibility_results=eval_results,
            profile=session.profile.model_dump(exclude_none=True),
        )

        sources: List[OfficialSource] = [s.source for s in schemes]
        session.transcript.append({"role": "assistant", "text": reply_text, "timestamp": _now_iso()})

        return AssistantTurnResponse(
            session_id=session.session_id,
            language=session.language,
            ai_mode=ai_mode,
            voice_mode=self.voice.mode,
            telephony_mode=self.exotel.mode,
            reply_text=reply_text,
            spoken_summary=spoken_summary,
            detected_intent=intent,
            recommended_schemes=chunks,
            eligibility_results=eval_results,
            extracted_profile=session.profile.model_dump(exclude_none=True),
            quick_options=_quick_options(session.language),
            sources=sources,
            timestamp=_now_iso(),
        )


_call_manager_instance: Optional[CallSessionManager] = None


def get_call_manager() -> CallSessionManager:
    global _call_manager_instance
    if _call_manager_instance is None:
        _call_manager_instance = CallSessionManager()
    return _call_manager_instance
