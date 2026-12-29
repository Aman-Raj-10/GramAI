from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Literal, Optional, Tuple

from app.config import get_settings
from app.models import RetrievedChunk, Scheme, SchemeEligibilityResult

logger = logging.getLogger(__name__)

AIMode = Literal["LIVE_GEMINI", "LOCAL_RAG_FALLBACK"]

_LANG_NAMES = {"en": "English", "hi": "Hindi", "gu": "Gujarati"}

_MISSING_FIELD_QUESTIONS: Dict[str, Dict[str, str]] = {
    "owns_land": {
        "en": "Do you own agricultural land in your family's name?",
        "hi": "क्या आपके परिवार के नाम पर खेती की जमीन है?",
        "gu": "શું તમારા પરિવારના નામે ખેતીની જમીન છે?",
    },
    "land_hectares": {
        "en": "Roughly how many hectares or acres of cultivable land do you have?",
        "hi": "आपके पास लगभग कितने हेक्टेयर या एकड़ खेती की जमीन है?",
        "gu": "તમારી પાસે અંદાજે કેટલા હેક્ટર કે એકર ખેતીની જમીન છે?",
    },
    "age": {
        "en": "What is your age?",
        "hi": "आपकी उम्र कितनी है?",
        "gu": "તમારી ઉંમર કેટલી છે?",
    },
    "gender": {
        "en": "Are you applying as a woman or a man?",
        "hi": "क्या आवेदन महिला के नाम से है या पुरुष के नाम से?",
        "gu": "શું અરજી મહિલાના નામે છે કે પુરુષના નામે?",
    },
    "state": {
        "en": "Which state do you live in?",
        "hi": "आप किस राज्य में रहते हैं?",
        "gu": "તમે કયા રાજ્યમાં રહો છો?",
    },
    "is_rural": {
        "en": "Do you live in a village (rural area)?",
        "hi": "क्या आप गांव (ग्रामीण क्षेत्र) में रहते हैं?",
        "gu": "શું તમે ગામડા (ગ્રામીણ વિસ્તાર) માં રહો છો?",
    },
    "is_farmer": {
        "en": "Are you currently farming or doing dairy or animal husbandry?",
        "hi": "क्या आप खेती, डेयरी या पशुपालन करते हैं?",
        "gu": "શું તમે ખેતી, ડેરી કે પશુપાલન કરો છો?",
    },
    "is_income_tax_payer": {
        "en": "Does anyone in your household pay income tax?",
        "hi": "क्या आपके परिवार में कोई आयकर भरता है?",
        "gu": "શું તમારા પરિવારમાં કોઈ આવકવેરો ભરે છે?",
    },
    "is_govt_employee": {
        "en": "Is anyone in your household a regular government employee?",
        "hi": "क्या परिवार में कोई नियमित सरकारी कर्मचारी है?",
        "gu": "શું પરિવારમાં કોઈ કાયમી સરકારી કર્મચારી છે?",
    },
    "is_existing_lpg_household": {
        "en": "Does your household already have an LPG gas connection?",
        "hi": "क्या आपके घर में पहले से गैस कनेक्शन है?",
        "gu": "શું તમારા ઘરમાં પહેલેથી ગેસ કનેક્શન છે?",
    },
    "is_kutcha_or_houseless": {
        "en": "Do you live in a kutcha house or do you not have a house yet?",
        "hi": "क्या आप कच्चे मकान में रहते हैं या आपके पास पक्का घर नहीं है?",
        "gu": "શું તમે કાચા મકાનમાં રહો છો કે તમારી પાસે પાકું ઘર નથી?",
    },
    "is_bpl_or_secc_deprived": {
        "en": "Does your family have a BPL ration card or fall under a poor household list?",
        "hi": "क्या आपके परिवार के पास BPL राशन कार्ड है?",
        "gu": "શું તમારા પરિવાર પાસે BPL રેશન કાર્ડ છે?",
    },
    "willing_manual_work": {
        "en": "Are adult family members willing to do unskilled manual work under MGNREGA?",
        "hi": "क्या घर के वयस्क सदस्य मनरेगा में मजदूरी का काम करने को तैयार हैं?",
        "gu": "શું ઘરના પુખ્ત સભ્યો મનરેગા હેઠળ મજૂરી કામ કરવા તૈયાર છે?",
    },
    "covered_by_nps_esic_epfo": {
        "en": "Are you already enrolled in NPS, ESIC, or EPFO?",
        "hi": "क्या आप पहले से NPS, ESIC या EPFO में जुड़े हैं?",
        "gu": "શું તમે પહેલેથી NPS, ESIC કે EPFO માં જોડાયેલા છો?",
    },
    "has_water_source": {
        "en": "Do you have a borewell or well on your farm?",
        "hi": "क्या आपके खेत पर बोरवेल या कुआं है?",
        "gu": "શું તમારા ખેતરમાં બોરવેલ કે કૂવો છે?",
    },
}


def _follow_up_question(er: Optional[SchemeEligibilityResult], language: str) -> Optional[str]:
    if not er or not er.missing_fields or er.status == "not_eligible":
        return None
    field = er.missing_fields[0]
    entry = _MISSING_FIELD_QUESTIONS.get(field)
    if entry:
        return entry.get(language) or entry["en"]
    return None


class GeminiService:
    """Grounded Gemini API adapter with transparent LOCAL_RAG_FALLBACK mode."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def mode(self) -> AIMode:
        return "LIVE_GEMINI" if self.settings.gemini_configured else "LOCAL_RAG_FALLBACK"

    def _build_grounding_context(
        self,
        schemes: List[Scheme],
        eligibility_results: List[SchemeEligibilityResult],
        language: str,
    ) -> str:
        elig_map = {r.scheme_id: r for r in eligibility_results}
        blocks = []
        for s in schemes:
            er = elig_map.get(s.id)
            blocks.append(
                {
                    "id": s.id,
                    "name": s.name.get(language),
                    "category": s.category,
                    "summary": s.summary.get(language),
                    "benefits": s.benefits.get(language),
                    "eligibility": s.eligibility_summary.get(language),
                    "exclusions": s.exclusions.get(language),
                    "documents": s.documents.get(language),
                    "application_steps": s.application_steps.get(language),
                    "portal_url": s.source.portal_url,
                    "helplines": s.source.helplines,
                    "rule_engine_status": er.status if er else "not_evaluated",
                    "missing_fields": er.missing_fields if er else [],
                    "suggested_follow_up_question": _follow_up_question(er, language),
                }
            )
        return json.dumps(blocks, ensure_ascii=False, indent=2)

    async def generate_grounded_reply(
        self,
        user_text: str,
        language: str,
        schemes: List[Scheme],
        chunks: List[RetrievedChunk],
        eligibility_results: List[SchemeEligibilityResult],
        profile: Dict[str, Any],
    ) -> Tuple[str, str, AIMode]:
        """Returns (reply_text, spoken_summary, ai_mode)."""
        if self.settings.gemini_configured and schemes:
            try:
                reply, spoken = await self._call_gemini(
                    user_text=user_text,
                    language=language,
                    schemes=schemes,
                    eligibility_results=eligibility_results,
                    profile=profile,
                )
                return reply, spoken, "LIVE_GEMINI"
            except Exception as exc:
                logger.warning("Gemini live call failed, falling back to LOCAL_RAG_FALLBACK: %s", exc)

        reply, spoken = self._local_rag_fallback(
            language=language,
            schemes=schemes,
            eligibility_results=eligibility_results,
        )
        return reply, spoken, "LOCAL_RAG_FALLBACK"

    async def _call_gemini(
        self,
        user_text: str,
        language: str,
        schemes: List[Scheme],
        eligibility_results: List[SchemeEligibilityResult],
        profile: Dict[str, Any],
    ) -> Tuple[str, str]:
        from google import genai
        from google.genai import types

        target_lang = _LANG_NAMES.get(language, "English")
        context_json = self._build_grounding_context(schemes, eligibility_results, language)

        system_instruction = (
            f"You are GramAI, a warm, respectful voice assistant helping Indian farmers and rural "
            f"citizens over an ordinary phone call. Always reply ONLY in {target_lang}. "
            f"STRICT GROUNDING: Only state facts, benefit amounts, documents, portals, and helpline "
            f"numbers from VERIFIED_SCHEMES_JSON. Never invent deadlines, percentages, or URLs. "
            f"NO BENEFIT GUARANTEE RULE: Never promise or guarantee that the caller will receive a "
            f"benefit. Whenever rule_engine_status is 'needs_info' or 'likely_eligible' (or any "
            f"missing_fields exist), clearly say eligibility is NOT confirmed yet and depends on "
            f"remaining details and official verification. Even when 'eligible', say 'likely "
            f"eligible subject to official verification'. "
            f"FOLLOW-UP QUESTION RULE: If the top scheme has a suggested_follow_up_question or "
            f"missing_fields, politely ask that ONE short follow-up question at the end of BOTH "
            f"reply_text and spoken_summary so the farmer can answer on the next turn. "
            f"VOICE STYLE RULE: Keep 'spoken_summary' very short, simple, and farmer-friendly — "
            f"at most 2 short sentences (under 38 words), NO markdown, NO URLs, NO long document lists. "
            f"Return valid JSON with exactly two string keys: "
            f"'reply_text' (concise, easy-to-read answer with official portal URL, helpline if available, "
            f"eligibility note, and follow-up question) and "
            f"'spoken_summary' (short natural spoken version for phone audio)."
        )

        prompt = (
            f"CALLER_PROFILE_JSON:\n{json.dumps(profile, ensure_ascii=False)}\n\n"
            f"VERIFIED_SCHEMES_JSON:\n{context_json}\n\n"
            f"CALLER_QUESTION:\n{user_text}"
        )

        client = genai.Client(api_key=self.settings.gemini_api_key)
        response = client.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.2,
                response_mime_type="application/json",
            ),
        )
        text = (response.text or "").strip()
        data = json.loads(text)
        reply_text = str(data.get("reply_text") or "").strip()
        spoken_summary = str(data.get("spoken_summary") or reply_text).strip()
        if not reply_text:
            raise ValueError("Empty Gemini response")
        return reply_text, spoken_summary

    def _local_rag_fallback(
        self,
        language: str,
        schemes: List[Scheme],
        eligibility_results: List[SchemeEligibilityResult],
    ) -> Tuple[str, str]:
        if not schemes:
            if language == "hi":
                msg = (
                    "मुझे अभी यह योजना नहीं मिली। आप पीएम-किसान, फसल बीमा, सोलर पंप, या आयुष्मान भारत "
                    "के बारे में पूछ सकते हैं। आप किस राज्य से बोल रहे हैं?"
                )
            elif language == "gu":
                msg = (
                    "મને આ યોજના મળી નથી. તમે PM-KISAN, પાક વીમો, સોલાર પંપ, કે આઈ-ખેડૂત વિશે "
                    "પૂછી શકો છો. તમે કયા રાજ્યમાંથી બોલો છો?"
                )
            else:
                msg = (
                    "I could not match a verified scheme yet. You can ask about PM-KISAN, crop insurance, "
                    "solar pumps, or Ayushman Bharat. Which state are you calling from?"
                )
            return msg, msg

        elig_map = {r.scheme_id: r for r in eligibility_results}
        top = schemes[0]
        er = elig_map.get(top.id)
        follow_up = _follow_up_question(er, language)
        incomplete = bool(er and (er.status in ("likely_eligible", "needs_info") or er.missing_fields))

        status_labels = {
            "en": {
                "eligible": "Eligible based on shared details (subject to official verification)",
                "likely_eligible": "Possibly eligible — more details needed, benefit not guaranteed",
                "needs_info": "Incomplete details — cannot confirm eligibility yet",
                "not_eligible": "Not eligible based on shared details",
            },
            "hi": {
                "eligible": "दी गई जानकारी से पात्र (अंतिम पुष्टि सरकारी सत्यापन से होगी)",
                "likely_eligible": "संभावित पात्र — पूरी जानकारी बाकी है, लाभ की गारंटी नहीं है",
                "needs_info": "जानकारी अधूरी है — अभी पात्रता की पुष्टि नहीं हो सकती",
                "not_eligible": "दी गई जानकारी के आधार पर अपात्र",
            },
            "gu": {
                "eligible": "આપેલી વિગતો મુજબ પાત્ર (અંતિમ મંજૂરી સરકારી ચકાસણી પછી)",
                "likely_eligible": "સંભવિત પાત્ર — વધુ વિગતો બાકી છે, લાભની ખાતરી નથી",
                "needs_info": "વિગતો અધૂરી છે — અત્યારે પાત્રતા નક્કી નથી થઈ શકતી",
                "not_eligible": "આપેલી વિગતો મુજબ અપાત્ર",
            },
        }

        status_line = status_labels.get(language, status_labels["en"]).get(
            er.status if er else "needs_info", ""
        )
        helpline_str = ", ".join(top.source.helplines) if top.source.helplines else None
        docs = top.documents.get(language)[:4]
        benefits = top.benefits.get(language)[:2]

        if language == "hi":
            lines = [
                f"**{top.name.get('hi')}**",
                top.summary.get("hi"),
                "",
                f"पात्रता स्थिति: {status_line}",
                f"मुख्य लाभ: {' | '.join(benefits)}",
                f"जरूरी दस्तावेज: {', '.join(docs)}",
                f"आधिकारिक पोर्टल: {top.source.portal_url}",
            ]
            if helpline_str:
                lines.append(f"हेल्पलाइन: {helpline_str}")
            if follow_up:
                lines.append(f"अगला सवाल: {follow_up}")
            if len(schemes) > 1:
                others = ", ".join(s.short_name for s in schemes[1:3])
                lines.append(f"अन्य संबंधित योजनाएं: {others}")

            if incomplete and follow_up:
                spoken = (
                    f"{top.short_name} आपके काम आ सकती है, पर अभी पूरी जानकारी के बिना लाभ पक्का नहीं है। "
                    f"{follow_up}"
                )
            elif er and er.status == "not_eligible":
                spoken = (
                    f"दी गई जानकारी के अनुसार {top.short_name} लागू नहीं लगती। "
                    f"क्या आप किसी दूसरी योजना के बारे में पूछना चाहते हैं?"
                )
            else:
                spoken = (
                    f"{top.short_name} के लिए आप पात्र दिखते हैं, अंतिम फैसला सरकारी जांच से होगा। "
                    f"आधार और जमीन के कागज साथ रखें।"
                )
                if helpline_str:
                    spoken += f" हेल्पलाइन नंबर {top.source.helplines[0]} है।"
        elif language == "gu":
            lines = [
                f"**{top.name.get('gu')}**",
                top.summary.get("gu"),
                "",
                f"પાત્રતા સ્થિતિ: {status_line}",
                f"મુખ્ય લાભ: {' | '.join(benefits)}",
                f"જરૂરી દસ્તાવેજો: {', '.join(docs)}",
                f"સત્તાવાર પોર્ટલ: {top.source.portal_url}",
            ]
            if helpline_str:
                lines.append(f"હેલ્પલાઇન: {helpline_str}")
            if follow_up:
                lines.append(f"આગળનો પ્રશ્ન: {follow_up}")
            if len(schemes) > 1:
                others = ", ".join(s.short_name for s in schemes[1:3])
                lines.append(f"અન્ય સંબંધિત યોજનાઓ: {others}")

            if incomplete and follow_up:
                spoken = (
                    f"{top.short_name} ઉપયોગી થઈ શકે છે, પણ પૂરી વિગત વગર લાભની ખાતરી નથી. "
                    f"{follow_up}"
                )
            elif er and er.status == "not_eligible":
                spoken = (
                    f"આપેલી વિગત મુજબ {top.short_name} લાગુ નથી પડતી. "
                    f"શું તમે બીજી કોઈ યોજના વિશે જાણવા માંગો છો?"
                )
            else:
                spoken = (
                    f"{top.short_name} માટે તમે પાત્ર લાગો છો, અંતિમ મંજૂરી સરકારી ચકાસણી પછી થશે. "
                    f"આધાર અને જમીનના દસ્તાવેજ તૈયાર રાખો."
                )
                if helpline_str:
                    spoken += f" હેલ્પલાઇન નંબર {top.source.helplines[0]} છે."
        else:
            lines = [
                f"**{top.name.get('en')}**",
                top.summary.get("en"),
                "",
                f"Eligibility check: {status_line}",
                f"Key benefits: {' | '.join(benefits)}",
                f"Required documents: {', '.join(docs)}",
                f"Official portal: {top.source.portal_url}",
            ]
            if helpline_str:
                lines.append(f"Helpline: {helpline_str}")
            if follow_up:
                lines.append(f"Next question: {follow_up}")
            if len(schemes) > 1:
                others = ", ".join(s.short_name for s in schemes[1:3])
                lines.append(f"Other relevant schemes: {others}")

            if incomplete and follow_up:
                spoken = (
                    f"{top.short_name} may help you, but benefits cannot be confirmed without more details. "
                    f"{follow_up}"
                )
            elif er and er.status == "not_eligible":
                spoken = (
                    f"Based on what you shared, {top.short_name} does not seem to fit. "
                    f"Would you like to check another scheme?"
                )
            else:
                spoken = (
                    f"Based on your details, you appear eligible for {top.short_name}, subject to official verification. "
                    f"Keep your Aadhaar and land records ready."
                )
                if helpline_str:
                    spoken += f" You can call helpline {top.source.helplines[0]}."

        return "\n".join(lines), spoken


_gemini_instance: GeminiService | None = None


def get_gemini_service() -> GeminiService:
    global _gemini_instance
    if _gemini_instance is None:
        _gemini_instance = GeminiService()
    return _gemini_instance
