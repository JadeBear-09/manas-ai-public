"""Transparent, rule-based Manas Prakriti scoring.

Nothing in this module knows a question, a weight or a type: all of it comes from the
:class:`~manas_ai.content.loader.ContentBundle`. The language model never runs here.

Pipeline
--------
1. Rescale each answer to x ∈ [0, 1].
2. Guna scores   G(k) = Σ|w(i,k)|·x'(i,k) / Σ|w(i,k)|   (x' = 1 − x for negative weights).
3. Facet levels  same formula over facet weights.
4. Candidate types = types of the dominant Guna (or co-dominant Gunas).
5. Similarity of the facet profile to each candidate; thresholds decide clear / leaning / mixed / unclear.
6. Response-quality checks can downgrade the result to "unclear".
"""

from __future__ import annotations

from collections.abc import Mapping
from statistics import median

from ..content.loader import ContentBundle
from ..content.schemas import PrakritiType
from .models import (
    AssessmentResult,
    Classification,
    GunaScore,
    Quality,
    TraceItem,
    TypeMatch,
    whole_percents,
)


class IncompleteAnswers(ValueError):
    """Too few valid answers to compute a result."""


def _rescale(value: int, lo: int, hi: int) -> float:
    return (value - lo) / (hi - lo)


def _weighted(xs: Mapping[str, float], weights: Mapping[str, float]) -> float | None:
    """The G(k) formula for one dimension. ``weights`` maps item id → signed weight."""
    num = den = 0.0
    for item_id, w in weights.items():
        if w == 0 or item_id not in xs:
            continue
        x = xs[item_id] if w > 0 else 1.0 - xs[item_id]
        num += abs(w) * x
        den += abs(w)
    return None if den == 0 else num / den


def similarity(levels: Mapping[str, float], t: PrakritiType, c: ContentBundle) -> float:
    rules = c.thresholds.type_match
    num = den = 0.0
    for facet, expected in t.profile.items():
        if facet not in levels:
            continue
        salient = expected >= rules.salient_high or expected <= rules.salient_low
        w = rules.salient_weight if salient else 1.0
        num += w * abs(levels[facet] - expected)
        den += w
    return 0.0 if den == 0 else 1.0 - num / den


def _quality(c: ContentBundle, answers: Mapping[str, int], seconds: Mapping[str, float] | None) -> Quality:
    rules = c.thresholds.quality
    n_items = len(c.questionnaire.items)
    values = list(answers.values())
    same_ratio = max(values.count(v) for v in set(values)) / len(values) if values else 0.0
    med = median(seconds.values()) if seconds else None

    inconsistent: list[tuple[str, str]] = []
    for a, b in rules.opposite_pairs:
        if a in answers and b in answers:
            both_agree = answers[a] >= 4 and answers[b] >= 4
            both_disagree = answers[a] <= 2 and answers[b] <= 2
            if both_agree or both_disagree:
                inconsistent.append((a, b))

    flags: list[str] = []
    if same_ratio > rules.straightline_max_same_ratio:
        flags.append("straight_lining")
    if med is not None and med < rules.min_median_seconds_per_item:
        flags.append("too_fast")
    if len(inconsistent) > rules.max_inconsistent_pairs:
        flags.append("inconsistent")
    return Quality(
        answered_ratio=round(len(answers) / n_items, 3),
        same_answer_ratio=round(same_ratio, 3),
        median_seconds=None if med is None else round(med, 2),
        inconsistent_pairs=inconsistent,
        flags=flags,
    )


def _classify(c: ContentBundle, matches: list[TypeMatch], quality: Quality) -> Classification:
    rules = c.thresholds.type_match
    if quality.flags:
        return Classification(
            kind="unclear", types=[], margin=0.0, reason="response_quality:" + ",".join(quality.flags)
        )
    best = matches[0]
    second = matches[1] if len(matches) > 1 else None
    margin = best.similarity - (second.similarity if second else 0.0)

    if best.similarity < rules.mixed_min_similarity:
        return Classification(kind="unclear", types=[], margin=round(margin, 4), reason="no_close_match")
    if best.similarity >= rules.clear_min_similarity and margin >= rules.clear_min_margin:
        return Classification(kind="clear", types=[best.type_id], margin=round(margin, 4), reason="ok")
    if second and second.similarity >= rules.mixed_min_similarity and margin < rules.clear_min_margin:
        return Classification(
            kind="mixed",
            types=[best.type_id, second.type_id],
            margin=round(margin, 4),
            reason="close_runner_up",
        )
    return Classification(
        kind="leaning", types=[best.type_id], margin=round(margin, 4), reason="moderate_match"
    )


def score(
    c: ContentBundle,
    answers: Mapping[str, int],
    seconds: Mapping[str, float] | None = None,
    min_answered_ratio: float | None = None,
) -> AssessmentResult:
    """Score a set of Likert answers keyed by item id. Unknown ids are ignored.

    ``min_answered_ratio`` overrides the content's floor; the adaptive questionnaire passes a lower one
    because it stops once the result is settled (see :mod:`.adaptive`)."""
    scale = c.questionnaire.scale
    known = {i.id for i in c.questionnaire.items}
    clean = {k: int(v) for k, v in answers.items() if k in known and scale.min <= int(v) <= scale.max}
    floor = c.thresholds.quality.min_answered_ratio if min_answered_ratio is None else min_answered_ratio
    if not clean or len(clean) / len(known) < floor:
        raise IncompleteAnswers(f"answered {len(clean)} of {len(known)} items; need at least {floor:.0%}")
    xs = {k: _rescale(v, scale.min, scale.max) for k, v in clean.items()}
    weights = c.weights.items

    # Guna scores and trace
    guna_scores: dict[str, float] = {}
    trace: dict[str, list[TraceItem]] = {}
    for g in c.gunas:
        col = {iid: w.guna.get(g, 0.0) for iid, w in weights.items()}
        guna_scores[g] = _weighted(xs, col) or 0.0
        den = sum(abs(w) for iid, w in col.items() if w and iid in xs)
        contribs = [
            TraceItem(
                item_id=iid,
                answer=clean[iid],
                contribution=round(abs(w) * (xs[iid] if w > 0 else 1 - xs[iid]) / den, 4),
            )
            for iid, w in col.items()
            if w and iid in xs and den
        ]
        trace[g] = sorted(contribs, key=lambda t: t.contribution, reverse=True)[:3]

    total = sum(guna_scores.values()) or 1.0
    percents = whole_percents([s / total for s in guna_scores.values()])
    gunas = [
        GunaScore(guna=g, score=round(s, 4), share=round(s / total, 4), percent=pct)
        for (g, s), pct in zip(guna_scores.items(), percents, strict=True)
    ]
    ranked = sorted(guna_scores, key=lambda g: guna_scores[g], reverse=True)
    top = guna_scores[ranked[0]]
    dominant = [g for g in ranked if top - guna_scores[g] <= c.thresholds.guna.co_dominant_margin]

    # Domain breakdown: Guna scores restricted to each domain's items
    domains: dict[str, dict[str, float]] = {}
    for d in c.dimensions.domains:
        ids = {i.id for i in c.questionnaire.items if i.domain == d.id}
        row: dict[str, float] = {}
        for g in c.gunas:
            val = _weighted(xs, {iid: weights[iid].guna.get(g, 0.0) for iid in ids if iid in weights})
            if val is not None:
                row[g] = round(val, 4)
        domains[d.id] = row

    # Facet levels
    facets: dict[str, float] = {}
    for f in c.facets:
        val = _weighted(xs, {iid: w.facet.get(f, 0.0) for iid, w in weights.items()})
        if val is not None:
            facets[f] = round(val, 4)

    # Type matching within the dominant Guna(s)
    candidates = [t for t in c.types.types if t.guna in dominant]
    matches = sorted(
        (
            TypeMatch(type_id=t.id, guna=t.guna, similarity=round(similarity(facets, t, c), 4))
            for t in candidates
        ),
        key=lambda m: m.similarity,
        reverse=True,
    )

    quality = _quality(c, clean, seconds)
    return AssessmentResult(
        content_version=c.version,
        gunas=gunas,
        dominant_gunas=dominant,
        domains=domains,
        facets=facets,
        matches=matches[:5],
        classification=_classify(c, matches, quality),
        quality=quality,
        trace=trace,
    )
