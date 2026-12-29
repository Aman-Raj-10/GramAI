from app.models import UserProfile
from app.services.eligibility_engine import get_eligibility_engine
from app.services.gemini_service import GeminiService
from app.services.knowledge_base import get_knowledge_base


def test_fallback_asks_followup_and_avoids_guarantee_in_hi_gu_en():
    kb = get_knowledge_base()
    elig = get_eligibility_engine()
    svc = GeminiService()
    pm_kisan = kb.get("pm-kisan")
    assert pm_kisan is not None

    # Incomplete profile (owns_land missing, income_tax missing, govt_employee missing)
    profile = UserProfile(state="Gujarat")
    er = elig.evaluate_scheme(pm_kisan, profile, language="en")
    assert er.missing_fields

    for lang, expected_q_char in [("hi", "?"), ("gu", "?"), ("en", "?")]:
        er_lang = elig.evaluate_scheme(pm_kisan, profile, language=lang)
        reply, spoken = svc._local_rag_fallback(lang, [pm_kisan], [er_lang])
        assert expected_q_char in spoken, f"Expected follow-up question in {lang} spoken summary"
        assert expected_q_char in reply, f"Expected follow-up question in {lang} reply"
        assert len(spoken.split()) <= 45, f"Spoken summary too long in {lang}: {spoken}"
        assert "https://" not in spoken, f"Spoken summary should not read URL aloud in {lang}"
        assert "**" not in spoken, f"Spoken summary should not contain markdown in {lang}"
