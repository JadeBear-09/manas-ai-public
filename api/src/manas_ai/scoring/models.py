"""Result shapes returned by the scoring engine (also the API response schema)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, model_validator

ResultKind = Literal["clear", "leaning", "mixed", "unclear"]


class GunaScore(BaseModel):
    guna: str
    score: float
    """G(k) from proposal §7, 0..1."""
    share: float
    """score / sum of all Guna scores, for the balance bars."""
    percent: int | None = None
    """``share`` as a whole number; the three always add up to 100 (Sattva : Rajas : Tamas)."""


def whole_percents(shares: list[float]) -> list[int]:
    """Round shares to whole percentages that add up to exactly 100 (largest remainder)."""
    total = sum(shares)
    if total <= 0:
        return [0] * len(shares)
    raw = [100 * s / total for s in shares]
    out = [int(r) for r in raw]
    by_remainder = sorted(range(len(raw)), key=lambda i: (raw[i] - out[i], raw[i]), reverse=True)
    for i in by_remainder[: 100 - sum(out)]:
        out[i] += 1
    return out


class TypeMatch(BaseModel):
    type_id: str
    guna: str
    similarity: float


class TraceItem(BaseModel):
    item_id: str
    answer: int
    contribution: float
    """This item's share of the Guna score (0..1)."""


class Quality(BaseModel):
    answered_ratio: float
    same_answer_ratio: float
    median_seconds: float | None
    inconsistent_pairs: list[tuple[str, str]]
    flags: list[str]


class Classification(BaseModel):
    kind: ResultKind
    types: list[str]
    margin: float
    reason: str


class AssessmentResult(BaseModel):
    content_version: str
    gunas: list[GunaScore]
    dominant_gunas: list[str]
    domains: dict[str, dict[str, float]]
    facets: dict[str, float]
    matches: list[TypeMatch]
    classification: Classification
    quality: Quality
    trace: dict[str, list[TraceItem]]

    @model_validator(mode="after")
    def _fill_percents(self) -> AssessmentResult:
        """Results stored before ``percent`` existed get it from their shares."""
        if any(g.percent is None for g in self.gunas):
            for g, pct in zip(self.gunas, whole_percents([g.share for g in self.gunas]), strict=True):
                g.percent = pct
        return self
