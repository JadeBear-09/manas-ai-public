"""Can the questionnaire tell the sixteen types apart?

For each type we build the answers an "ideal" person of that type would give, by predicting
every item from the type's facet profile, then rounding to the Likert scale. We then score those
answers. If the engine does not return the same type, the content (items, weights or profiles)
cannot separate it, and ``manas-content`` reports that as a problem.

This is a self-consistency check on the content, not evidence of validity on real people.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..content.loader import ContentBundle
from ..content.schemas import PrakritiType
from .engine import score


def ideal_answers(c: ContentBundle, t: PrakritiType, neutral: float = 0.5) -> dict[str, int]:
    scale = c.questionnaire.scale
    answers: dict[str, int] = {}
    for item in c.questionnaire.items:
        num = den = 0.0
        for facet, w in c.weights.items[item.id].facet.items():
            level = t.profile.get(facet, neutral)
            num += abs(w) * (level if w > 0 else 1.0 - level)
            den += abs(w)
        x = num / den if den else neutral
        answers[item.id] = round(scale.min + x * (scale.max - scale.min))
    return answers


@dataclass
class IdentifiabilityReport:
    total: int = 0
    recovered: int = 0
    confusions: dict[str, str] = field(default_factory=dict)

    @property
    def problems(self) -> list[str]:
        return [
            f"identifiability: ideal '{tid}' answers are classified as '{got}'"
            for tid, got in self.confusions.items()
        ]


def identifiability_report(c: ContentBundle) -> IdentifiabilityReport:
    report = IdentifiabilityReport(total=len(c.types.types))
    for t in c.types.types:
        if c.weights.items.keys() != {i.id for i in c.questionnaire.items}:
            break  # structural problems are reported by validate()
        result = score(c, ideal_answers(c, t))
        top = result.matches[0].type_id if result.matches else "none"
        if top == t.id:
            report.recovered += 1
        else:
            report.confusions[t.id] = top
    return report
