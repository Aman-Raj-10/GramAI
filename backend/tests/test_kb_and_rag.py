from app.services.knowledge_base import get_knowledge_base
from app.services.rag_engine import get_rag_engine


def test_knowledge_base_loads_verified_schemes():
    kb = get_knowledge_base()
    assert kb.count() == 12
    assert kb.get("pm-kisan") is not None
    assert kb.get("pmfby") is not None
    assert kb.get("ikhedut-gujarat") is not None

    for scheme in kb.all():
        assert scheme.source.portal_url.startswith("https://")
        assert ".gov.in" in scheme.source.portal_url or ".nic.in" in scheme.source.portal_url
        assert scheme.name.en and scheme.name.hi and scheme.name.gu
        assert len(scheme.documents.en) >= 1
        assert len(scheme.application_steps.en) >= 1


def test_rag_english_search():
    rag = get_rag_engine()
    res = rag.search("crop insurance rain damage kharif", language="en", top_k=3)
    assert res
    assert res[0].scheme_id == "pmfby"


def test_rag_hindi_search():
    rag = get_rag_engine()
    res = rag.search("सोलर पंप सब्सिडी सिंचाई", language="hi", top_k=3)
    assert res
    assert res[0].scheme_id == "pm-kusum"


def test_rag_gujarati_search():
    rag = get_rag_engine()
    res = rag.search("ગુજરાત ટ્રેક્ટર સબસિડી 7/12", language="gu", top_k=3)
    assert res
    assert res[0].scheme_id == "ikhedut-gujarat"


def test_rag_state_filter_excludes_gujarat_only_scheme():
    rag = get_rag_engine()
    res = rag.search("tractor subsidy farmer", language="en", top_k=12, state="Maharashtra")
    assert all(r.scheme_id != "ikhedut-gujarat" for r in res)
