from __future__ import annotations

from typing import Any, List, Optional

from app.models import (
    EligibilityRule,
    EligibilityStatus,
    RuleEvaluation,
    Scheme,
    SchemeEligibilityResult,
    UserProfile,
)
from app.services.knowledge_base import KnowledgeBase, get_knowledge_base


def _eval_rule(rule: EligibilityRule, profile: UserProfile, language: str) -> RuleEvaluation:
    val: Any = getattr(profile, rule.field, None)
    label = rule.label.get(language)

    if val is None:
        return RuleEvaluation(
            field=rule.field,
            label=label,
            passed=None,
            is_exclusion=rule.is_exclusion,
            reason=f"Missing information: {rule.field}",
        )

    op = rule.operator
    target = rule.value
    passed = False

    if op == "bool_true":
        passed = bool(val) is True
    elif op == "bool_false":
        passed = bool(val) is False
    elif op == "eq":
        if isinstance(val, str) and isinstance(target, str):
            passed = val.strip().lower() == target.strip().lower()
        else:
            passed = val == target
    elif op == "neq":
        passed = val != target
    elif op == "in":
        passed = isinstance(target, list) and val in target
    elif op == "lte":
        passed = float(val) <= float(target)
    elif op == "gte":
        passed = float(val) >= float(target)
    elif op == "lt":
        passed = float(val) < float(target)
    elif op == "gt":
        passed = float(val) > float(target)

    if passed:
        reason = f"Satisfied ({val})"
    else:
        reason = f"Not satisfied (provided: {val})"

    return RuleEvaluation(
        field=rule.field,
        label=label,
        passed=passed,
        is_exclusion=rule.is_exclusion,
        reason=reason,
    )


class EligibilityEngine:
    """Deterministic, auditable rule-based eligibility screening engine."""

    def __init__(self, kb: Optional[KnowledgeBase] = None) -> None:
        self.kb = kb or get_knowledge_base()

    def evaluate_scheme(
        self,
        scheme: Scheme,
        profile: UserProfile,
        language: str = "en",
    ) -> SchemeEligibilityResult:
        evals: List[RuleEvaluation] = [_eval_rule(r, profile, language) for r in scheme.rules]
        matched = [e for e in evals if e.passed is True]
        failed = [e for e in evals if e.passed is False]
        missing = [e.field for e in evals if e.passed is None]

        # Special OR-logic for schemes with alternative pathways (PM-JAY: SECC OR 70+ senior citizen)
        if scheme.id == "pm-jay":
            age_ok = profile.age is not None and profile.age >= 70
            secc_ok = profile.is_bpl_or_secc_deprived is True
            if age_ok or secc_ok:
                status: EligibilityStatus = "eligible"
                missing = []
                score = 1.0
            elif profile.is_bpl_or_secc_deprived is False and profile.age is not None and profile.age < 70:
                status = "not_eligible"
                score = 0.1
            else:
                status = "needs_info"
                score = 0.45
        else:
            required_rules = [r for r in scheme.rules if r.required]
            required_evals = [e for r, e in zip(scheme.rules, evals) if r.required]
            req_failed = [e for e in required_evals if e.passed is False]
            req_missing = [e for e in required_evals if e.passed is None]

            if req_failed:
                status = "not_eligible"
                score = round(len(matched) / max(len(evals), 1) * 0.35, 3)
            elif not required_rules:
                status = "likely_eligible"
                score = 0.75
            elif req_missing:
                if matched:
                    status = "likely_eligible"
                    score = round(0.55 + 0.35 * (len(matched) / len(required_rules)), 3)
                else:
                    status = "needs_info"
                    score = 0.4
            else:
                status = "eligible"
                score = 1.0

        # Ensure state-scoped schemes exclude mismatched states clearly
        if scheme.states and profile.state:
            allowed = {st.lower() for st in scheme.states}
            if profile.state.strip().lower() not in allowed:
                status = "not_eligible"
                score = 0.05

        return SchemeEligibilityResult(
            scheme_id=scheme.id,
            short_name=scheme.short_name,
            name=scheme.name.get(language),
            category=scheme.category,
            scope=scheme.scope,
            status=status,
            score=score,
            matched_rules=matched,
            failed_rules=failed,
            missing_fields=sorted(set(missing)),
            documents=scheme.documents.get(language),
            benefits=scheme.benefits.get(language),
            portal_url=scheme.source.portal_url,
            helplines=scheme.source.helplines,
        )

    def evaluate_all(
        self,
        profile: UserProfile,
        language: str = "en",
        scheme_ids: Optional[List[str]] = None,
    ) -> List[SchemeEligibilityResult]:
        if scheme_ids:
            schemes = [s for sid in scheme_ids if (s := self.kb.get(sid)) is not None]
        else:
            schemes = self.kb.all()

        results = [self.evaluate_scheme(s, profile, language=language) for s in schemes]
        status_rank = {
            "eligible": 0,
            "likely_eligible": 1,
            "needs_info": 2,
            "not_eligible": 3,
        }
        results.sort(key=lambda r: (status_rank[r.status], -r.score, r.short_name))
        return results


_engine_instance: Optional[EligibilityEngine] = None


def get_eligibility_engine() -> EligibilityEngine:
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = EligibilityEngine()
    return _engine_instance
