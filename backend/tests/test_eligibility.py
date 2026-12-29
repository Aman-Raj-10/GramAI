from app.models import UserProfile
from app.services.eligibility_engine import get_eligibility_engine


def test_small_gujarat_farmer_eligibility():
    engine = get_eligibility_engine()
    profile = UserProfile(
        state="Gujarat",
        is_rural=True,
        age=32,
        gender="male",
        is_farmer=True,
        owns_land=True,
        land_hectares=1.5,
        is_income_tax_payer=False,
        is_govt_employee=False,
        covered_by_nps_esic_epfo=False,
        willing_manual_work=True,
    )
    results = {r.scheme_id: r for r in engine.evaluate_all(profile, language="en")}
    assert results["pm-kisan"].status == "eligible"
    assert results["pm-kmy"].status == "eligible"
    assert results["ikhedut-gujarat"].status == "eligible"
    assert results["mgnrega"].status == "eligible"
    assert results["pmuy"].status == "not_eligible"  # male applicant


def test_income_tax_payer_excluded_from_pm_kisan_and_pm_kmy():
    engine = get_eligibility_engine()
    profile = UserProfile(
        owns_land=True,
        land_hectares=1.2,
        age=30,
        is_income_tax_payer=True,
        is_govt_employee=False,
        covered_by_nps_esic_epfo=False,
    )
    results = {r.scheme_id: r for r in engine.evaluate_all(profile, language="en")}
    assert results["pm-kisan"].status == "not_eligible"
    assert results["pm-kmy"].status == "not_eligible"


def test_senior_citizen_70_plus_eligible_for_pm_jay():
    engine = get_eligibility_engine()
    profile = UserProfile(age=72, is_bpl_or_secc_deprived=False)
    results = {r.scheme_id: r for r in engine.evaluate_all(profile, language="hi")}
    assert results["pm-jay"].status == "eligible"
    assert "आयुष्मान" in results["pm-jay"].name


def test_woman_bpl_without_lpg_eligible_for_ujjwala():
    engine = get_eligibility_engine()
    profile = UserProfile(
        gender="female",
        age=28,
        is_existing_lpg_household=False,
        is_bpl_or_secc_deprived=True,
    )
    results = {r.scheme_id: r for r in engine.evaluate_all(profile, language="gu")}
    assert results["pmuy"].status == "eligible"


def test_missing_fields_return_needs_info_or_likely():
    engine = get_eligibility_engine()
    profile = UserProfile(owns_land=True)
    results = {r.scheme_id: r for r in engine.evaluate_all(profile, language="en")}
    assert results["pm-kisan"].status == "likely_eligible"
    assert "is_income_tax_payer" in results["pm-kisan"].missing_fields
