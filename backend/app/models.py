from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

LanguageCode = Literal["en", "hi", "gu"]
EligibilityStatus = Literal["eligible", "likely_eligible", "needs_info", "not_eligible"]


class LocalizedText(BaseModel):
    en: str
    hi: str
    gu: str

    def get(self, lang: str) -> str:
        return getattr(self, lang, self.en) or self.en


class LocalizedList(BaseModel):
    en: List[str] = Field(default_factory=list)
    hi: List[str] = Field(default_factory=list)
    gu: List[str] = Field(default_factory=list)

    def get(self, lang: str) -> List[str]:
        return getattr(self, lang, self.en) or self.en


class EligibilityRule(BaseModel):
    field: str
    operator: Literal["eq", "neq", "in", "lte", "gte", "lt", "gt", "bool_true", "bool_false"]
    value: Any = None
    label: LocalizedText
    required: bool = True
    is_exclusion: bool = False


class OfficialSource(BaseModel):
    portal_name: str
    portal_url: str
    helplines: List[str] = Field(default_factory=list)
    support_note: Optional[str] = None
    verified_date: str


class Scheme(BaseModel):
    id: str
    short_name: str
    category: str
    scope: Literal["central", "state"]
    states: List[str] = Field(default_factory=list)  # empty means all India
    name: LocalizedText
    summary: LocalizedText
    benefits: LocalizedList
    eligibility_summary: LocalizedList
    exclusions: LocalizedList = Field(default_factory=LocalizedList)
    documents: LocalizedList
    application_steps: LocalizedList
    keywords: List[str] = Field(default_factory=list)
    rules: List[EligibilityRule] = Field(default_factory=list)
    source: OfficialSource


class UserProfile(BaseModel):
    state: Optional[str] = None
    is_rural: Optional[bool] = None
    age: Optional[int] = Field(default=None, ge=0, le=120)
    gender: Optional[Literal["male", "female", "other"]] = None
    is_farmer: Optional[bool] = None
    owns_land: Optional[bool] = None
    land_hectares: Optional[float] = Field(default=None, ge=0, le=1000)
    is_tenant_or_sharecropper: Optional[bool] = None
    does_allied_activities: Optional[bool] = None  # dairy, fisheries, animal husbandry
    is_income_tax_payer: Optional[bool] = None
    is_govt_employee: Optional[bool] = None
    is_existing_lpg_household: Optional[bool] = None
    is_kutcha_or_houseless: Optional[bool] = None
    is_bpl_or_secc_deprived: Optional[bool] = None
    willing_manual_work: Optional[bool] = None
    covered_by_nps_esic_epfo: Optional[bool] = None
    has_water_source: Optional[bool] = None


class RuleEvaluation(BaseModel):
    field: str
    label: str
    passed: Optional[bool]  # None means missing user info
    is_exclusion: bool = False
    reason: str


class SchemeEligibilityResult(BaseModel):
    scheme_id: str
    short_name: str
    name: str
    category: str
    scope: str
    status: EligibilityStatus
    score: float
    matched_rules: List[RuleEvaluation]
    failed_rules: List[RuleEvaluation]
    missing_fields: List[str]
    documents: List[str]
    benefits: List[str]
    portal_url: str
    helplines: List[str]


class EligibilityRequest(BaseModel):
    profile: UserProfile
    language: LanguageCode = "en"
    scheme_ids: Optional[List[str]] = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    language: LanguageCode = "en"
    top_k: int = Field(default=5, ge=1, le=12)
    category: Optional[str] = None
    state: Optional[str] = None


class RetrievedChunk(BaseModel):
    scheme_id: str
    short_name: str
    name: str
    score: float
    bm25_score: float
    tfidf_score: float
    snippet: str
    portal_url: str
    helplines: List[str]


class CallStartRequest(BaseModel):
    language: LanguageCode = "hi"
    caller_number: str = "+91-SIMULATOR"
    channel: Literal["simulator", "exotel"] = "simulator"


class CallTurnRequest(BaseModel):
    session_id: str
    user_text: str = Field(min_length=1, max_length=1000)
    dtmf_digit: Optional[str] = None
    language: Optional[LanguageCode] = None


class CallProfileUpdateRequest(BaseModel):
    session_id: str
    profile: UserProfile


class AssistantTurnResponse(BaseModel):
    session_id: str
    language: LanguageCode
    ai_mode: Literal["LIVE_GEMINI", "LOCAL_RAG_FALLBACK"]
    voice_mode: Literal["LIVE_BHASHINI", "BROWSER_SPEECH_OR_TEXT"]
    telephony_mode: Literal["LIVE_EXOTEL", "SIMULATOR"]
    reply_text: str
    spoken_summary: str
    detected_intent: str
    recommended_schemes: List[RetrievedChunk] = Field(default_factory=list)
    eligibility_results: List[SchemeEligibilityResult] = Field(default_factory=list)
    extracted_profile: Dict[str, Any] = Field(default_factory=dict)
    quick_options: List[str] = Field(default_factory=list)
    sources: List[OfficialSource] = Field(default_factory=list)
    timestamp: str
