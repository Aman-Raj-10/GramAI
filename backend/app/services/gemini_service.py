from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Literal, Tuple

from app.config import get_settings
from app.models import RetrievedChunk, Scheme, SchemeEligibilityResult

logger = logging.getLogger(__name__)

AIMode = Literal["LIVE_GEMINI", "LOCAL_RAG_FALLBACK"]

_LANG_NAMES = {"en": "English", "hi": "Hindi", "gu": "Gujarati"}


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
            f"You are GramAI, a calm, respectful multilingual voice assistant helping rural citizens "
            f"and farmers in India over an ordinary phone call. Always reply in {target_lang}. "
            f"STRICT GROUNDING RULE: Only state facts, benefit amounts, documents, portals, and "
            f"helpline numbers present in the VERIFIED_SCHEMES_JSON below. Never invent deadlines, "
            f"subsidy percentages, or URLs. If rule_engine_status is provided, repeat that exact status. "
            f"Return valid JSON with two keys: "
            f"'reply_text' (clear, concise, structured answer with portal URL & helpline) and "
            f"'spoken_summary' (2-3 short natural sentences suitable for reading aloud on a phone call)."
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
                    "मुझे आपके सवाल से जुड़ी सत्यापित योजना नहीं मिली। कृपया बताएं कि आप किस बारे में पूछना चाहते हैं — "
                    "जैसे पीएम-किसान, फसल बीमा, किसान क्रेडिट कार्ड, सोलर पंप, आवास, पेंशन, आयुष्मान भारत या गैस कनेक्शन।"
                )
            elif language == "gu":
                msg = (
                    "મને તમારા પ્રશ્ન માટે ચકાસાયેલ યોજના મળી નથી. કૃપા કરીને જણાવો કે તમે શેના વિશે જાણવા માંગો છો — "
                    "જેમ કે PM-KISAN, પાક વીમો, KCC, સોલાર પંપ, આવાસ, પેન્શન, આયુષ્માન ભારત અથવા આઈ-ખેડૂત."
                )
            else:
                msg = (
                    "I could not find a verified scheme matching that query. Please ask about farmer income support "
                    "(PM-KISAN), crop insurance (PMFBY), credit (KCC), solar pumps (PM-KUSUM), housing (PMAY-G), "
                    "pension (PM-KMY), health (PM-JAY), LPG (Ujjwala), MGNREGA, Soil Health Card, e-NAM, or iKhedut."
                )
            return msg, msg

        elig_map = {r.scheme_id: r for r in eligibility_results}
        top = schemes[0]
        er = elig_map.get(top.id)

        status_labels = {
            "en": {
                "eligible": "Eligible (based on provided details)",
                "likely_eligible": "Likely eligible (some details still needed)",
                "needs_info": "More details needed to confirm eligibility",
                "not_eligible": "Not eligible based on provided details",
            },
            "hi": {
                "eligible": "पात्र (दी गई जानकारी के आधार पर)",
                "likely_eligible": "संभावित पात्र (कुछ जानकारी और चाहिए)",
                "needs_info": "पात्रता जांचने के लिए और जानकारी चाहिए",
                "not_eligible": "दी गई जानकारी के आधार पर अपात्र",
            },
            "gu": {
                "eligible": "પાત્ર (આપેલી વિગતો મુજબ)",
                "likely_eligible": "સંભવિત પાત્ર (વધુ વિગતો જરૂરી)",
                "needs_info": "પાત્રતા તપાસવા વધુ વિગતો જરૂરી છે",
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
            if len(schemes) > 1:
                others = ", ".join(s.short_name for s in schemes[1:3])
                lines.append(f"अन्य संबंधित योजनाएं: {others}")
            spoken = (
                f"{top.name.get('hi')}। {benefits[0] if benefits else top.summary.get('hi')} "
                f"पात्रता स्थिति: {status_line}। "
                f"जरूरी दस्तावेज हैं: {', '.join(docs[:2])}।"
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
            if len(schemes) > 1:
                others = ", ".join(s.short_name for s in schemes[1:3])
                lines.append(f"અન્ય સંબંધિત યોજનાઓ: {others}")
            spoken = (
                f"{top.name.get('gu')}. {benefits[0] if benefits else top.summary.get('gu')} "
                f"પાત્રતા સ્થિતિ: {status_line}. "
                f"જરૂરી દસ્તાવેજો: {', '.join(docs[:2])}."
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
            if len(schemes) > 1:
                others = ", ".join(s.short_name for s in schemes[1:3])
                lines.append(f"Other relevant schemes: {others}")
            spoken = (
                f"{top.name.get('en')}. {benefits[0] if benefits else top.summary.get('en')} "
                f"Eligibility status: {status_line}. "
                f"Key documents needed include {', '.join(docs[:2])}."
            )
            if helpline_str:
                spoken += f" You can call the official helpline at {top.source.helplines[0]}."

        return "\n".join(lines), spoken


_gemini_instance: GeminiService | None = None


def get_gemini_service() -> GeminiService:
    global _gemini_instance
    if _gemini_instance is None:
        _gemini_instance = GeminiService()
    return _gemini_instance
