from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from app.models import (
    EligibilityRequest,
    LanguageCode,
    RetrievedChunk,
    SchemeEligibilityResult,
    SearchRequest,
)
from app.services.eligibility_engine import get_eligibility_engine
from app.services.knowledge_base import get_knowledge_base
from app.services.rag_engine import get_rag_engine

router = APIRouter(prefix="/api", tags=["schemes"])


def _serialize_scheme(scheme, lang: LanguageCode) -> dict:
    return {
        "id": scheme.id,
        "short_name": scheme.short_name,
        "category": scheme.category,
        "scope": scheme.scope,
        "states": scheme.states,
        "name": scheme.name.get(lang),
        "summary": scheme.summary.get(lang),
        "benefits": scheme.benefits.get(lang),
        "eligibility_summary": scheme.eligibility_summary.get(lang),
        "exclusions": scheme.exclusions.get(lang),
        "documents": scheme.documents.get(lang),
        "application_steps": scheme.application_steps.get(lang),
        "source": scheme.source.model_dump(),
        "rules_count": len(scheme.rules),
    }


@router.get("/schemes")
def list_schemes(
    language: LanguageCode = Query(default="en"),
    category: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
):
    kb = get_knowledge_base()
    items = kb.all(category=category, state=state)
    return {
        "count": len(items),
        "categories": kb.categories(),
        "language": language,
        "schemes": [_serialize_scheme(s, language) for s in items],
    }


@router.get("/schemes/{scheme_id}")
def get_scheme(scheme_id: str, language: LanguageCode = Query(default="en")):
    kb = get_knowledge_base()
    scheme = kb.get(scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail=f"Scheme '{scheme_id}' not found")
    return _serialize_scheme(scheme, language)


@router.post("/search", response_model=List[RetrievedChunk])
def search_schemes(payload: SearchRequest):
    rag = get_rag_engine()
    return rag.search(
        query=payload.query,
        language=payload.language,
        top_k=payload.top_k,
        category=payload.category,
        state=payload.state,
    )


@router.post("/eligibility", response_model=List[SchemeEligibilityResult])
def screen_eligibility(payload: EligibilityRequest):
    engine = get_eligibility_engine()
    return engine.evaluate_all(
        profile=payload.profile,
        language=payload.language,
        scheme_ids=payload.scheme_ids,
    )
