"""Pick the "about you" lines for a result, by rule, from content/scoring/portrait.yaml.

Only ids are returned (Gunas and facets). The web app turns them into sentences in the reader's
language from the content bundle, the same way it renders the plan.
"""

from __future__ import annotations

from collections.abc import Collection

from pydantic import BaseModel

from ..content.loader import ContentBundle
from .models import AssessmentResult


class PortraitKeys(BaseModel):
    lead: list[str]
    """Every dominant Guna: one, or two or three when they are co-dominant."""
    strengths: list[str]
    """Strength facets, strongest first."""
    growth: list[str]
    """At most one growth facet."""


def describe(c: ContentBundle, result: AssessmentResult) -> PortraitKeys | None:
    """None when the answers have quality flags: then we don't describe the person at all."""
    if result.quality.flags:
        return None
    p = c.portrait

    def top(phrases: Collection[str], minimum: float, n: int) -> list[str]:
        hits = [(level, f) for f, level in result.facets.items() if f in phrases and level >= minimum]
        return [f for _, f in sorted(hits, key=lambda x: (-x[0], x[1]))[:n]]

    growth = top(p.growth, p.growth_min, 1)
    # Skip strengths that would contradict the growth area ("steady under pressure" + "worry");
    # the next strongest one that fits takes its place.
    clash = {s for s, against in p.conflicts.items() if set(against) & set(growth)}
    return PortraitKeys(
        lead=list(result.dominant_gunas),
        strengths=top(p.strengths.keys() - clash, p.strength_min, p.max_strengths),
        growth=growth,
    )
