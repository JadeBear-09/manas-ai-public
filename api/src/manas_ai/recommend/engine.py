"""Rule-based recommendation engine.

The engine only selects practices from ``content/recommendations``; the language model may
later explain *why* a selected practice fits, but never adds one.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..content.loader import ContentBundle
from ..content.schemas import RuleCondition
from ..scoring.models import AssessmentResult


class Preferences(BaseModel):
    diets: list[str] = Field(default=[], max_length=20)
    conditions: list[str] = Field(default=[], max_length=20)


class Selected(BaseModel):
    id: str
    category: str
    priority: int
    because: list[str]
    """Rule ids that selected this practice; shown in the UI as the reason."""


class Excluded(BaseModel):
    id: str
    reason: str


class Plan(BaseModel):
    selected: list[Selected]
    by_category: dict[str, list[str]]
    days: list[str]
    """One new practice per day; each day keeps the practices of the days before it."""
    excluded: list[Excluded]


def _fires(when: RuleCondition, result: AssessmentResult, c: ContentBundle) -> bool:
    r = c.recommendations
    cls = result.classification
    if when.guna_dominant and not set(when.guna_dominant) & set(result.dominant_gunas):
        return False
    if when.facet_high and not all(
        result.facets.get(f, 0) >= r.facet_high_threshold for f in when.facet_high
    ):
        return False
    if when.facet_low and not all(result.facets.get(f, 1) <= r.facet_low_threshold for f in when.facet_low):
        return False
    return not (when.type_in and not set(when.type_in) & set(cls.types))


def recommend(c: ContentBundle, result: AssessmentResult, prefs: Preferences | None = None) -> Plan:
    prefs = prefs or Preferences()
    lib = {x.id: x for x in c.recommendations.library}

    chosen: dict[str, Selected] = {}
    for rule in c.recommendations.rules:
        if not _fires(rule.when, result, c):
            continue
        for rid in rule.recommend:
            if rid in chosen:
                chosen[rid].priority = max(chosen[rid].priority, rule.priority)
                chosen[rid].because.append(rule.id)
            else:
                chosen[rid] = Selected(
                    id=rid, category=lib[rid].category, priority=rule.priority, because=[rule.id]
                )

    excluded: list[Excluded] = []

    def allowed(rid: str) -> bool:
        rec = lib[rid]
        clash = set(rec.contraindications) & set(prefs.conditions)
        if clash:
            excluded.append(Excluded(id=rid, reason="condition:" + ",".join(sorted(clash))))
            return False
        diet_clash = set(rec.excludes_diets) & set(prefs.diets)
        if diet_clash:
            excluded.append(Excluded(id=rid, reason="diet:" + ",".join(sorted(diet_clash))))
            return False
        return True

    ordered = sorted((s for s in chosen.values() if allowed(s.id)), key=lambda s: (-s.priority, s.id))

    by_category: dict[str, list[str]] = {}
    selected: list[Selected] = []
    cap = c.recommendations.max_per_category
    for s in ordered:
        bucket = by_category.setdefault(s.category, [])
        if len(bucket) < cap:
            bucket.append(s.id)
            selected.append(s)

    # Day plan: round-robin across categories so each day brings a different kind of practice.
    queues = [list(ids) for ids in by_category.values()]
    days: list[str] = []
    while len(days) < c.recommendations.plan_days and any(queues):
        for q in queues:
            if q and len(days) < c.recommendations.plan_days:
                days.append(q.pop(0))
    for rid in c.recommendations.plan_foundation:
        if len(days) >= c.recommendations.plan_days:
            break
        if rid not in days and rid in lib and allowed(rid):
            days.append(rid)

    unique_excluded = list({e.id: e for e in excluded}.values())
    return Plan(selected=selected, by_category=by_category, days=days, excluded=unique_excluded)
