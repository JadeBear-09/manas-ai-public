"""Adaptive questionnaire: which item to ask next, and when to stop.

The order of questions adapts to earlier answers, but the result never does anything new: it is still
computed by :func:`~manas_ai.scoring.engine.score` over the expert weights and type profiles, and no
language model is involved.

How the next item is chosen
---------------------------
Each type predicts an answer to each item from its facet profile and the item's facet weights (the
same prediction the identifiability check uses). A person's answer is modelled as that prediction plus
spread ``answer_sd`` on the 0..1 scale. After each answer, every type gets a likelihood, and the next
item is the unanswered one with the largest expected information gain: the one whose answer is
expected to narrow the sixteen types down the most.

When it stops
-------------
After ``min_items`` answers, when the rule engine's result on the answers so far is "clear", the same
type has led for the last ``stable_for`` answers, and the selection model agrees on that type. The
items behind the response-quality checks (``opposite_pairs``) are always asked before stopping, so
those checks keep working, and every facet must have at least one answer, because the "about you" lines
and the plan are built from facet levels. Otherwise it continues, up to every item.

``confidence`` is the selection model's probability for its leading type, not a measured accuracy.
``progress`` is what the UI's bar shows: confidence held back by the minimum number of answers, and below
1 until the questionnaire actually stops, so the bar never reads "full" while questions remain.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from pydantic import BaseModel

from ..content.loader import ContentBundle
from .engine import score


class AdaptiveStep(BaseModel):
    next_item: str | None
    done: bool
    confidence: float
    progress: float
    asked: int
    reason: str


MAX_PROGRESS_BEFORE_DONE = 0.95


def _step(
    c: ContentBundle, next_item: str | None, confidence: float, asked: int, reason: str
) -> AdaptiveStep:
    done = next_item is None
    rules = c.thresholds.adaptive
    floor = asked / rules.min_items if rules and rules.enabled else asked / len(c.questionnaire.items)
    progress = 1.0 if done else min(MAX_PROGRESS_BEFORE_DONE, confidence, floor)
    return AdaptiveStep(
        next_item=next_item,
        done=done,
        confidence=round(confidence, 4),
        progress=round(progress, 4),
        asked=asked,
        reason=reason,
    )


_cache: list[tuple[ContentBundle, dict[str, dict[str, float]]]] = []


def _predictions(c: ContentBundle) -> dict[str, dict[str, float]]:
    """Expected answer (0..1) of each type to each item (cached for the loaded content bundle)."""
    for bundle, preds in _cache:
        if bundle is c:
            return preds
    preds = _compute_predictions(c)
    _cache[:] = [(c, preds)]
    return preds


def _compute_predictions(c: ContentBundle) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for t in c.types.types:
        row: dict[str, float] = {}
        for item in c.questionnaire.items:
            num = den = 0.0
            for facet, w in c.weights.items[item.id].facet.items():
                level = t.profile.get(facet, 0.5)
                num += abs(w) * (level if w > 0 else 1.0 - level)
                den += abs(w)
            row[item.id] = num / den if den else 0.5
        out[t.id] = row
    return out


def _answer_probs(predicted: float, levels: int, sd: float) -> list[float]:
    xs = [k / (levels - 1) for k in range(levels)]
    ws = [math.exp(-((x - predicted) ** 2) / (2 * sd * sd)) for x in xs]
    total = sum(ws)
    return [w / total for w in ws]


def _entropy(p: Sequence[float]) -> float:
    return -sum(x * math.log(x) for x in p if x > 0)


def _clean(c: ContentBundle, answers: Mapping[str, int]) -> dict[str, int]:
    scale = c.questionnaire.scale
    known = {i.id for i in c.questionnaire.items}
    return {k: int(v) for k, v in answers.items() if k in known and scale.min <= int(v) <= scale.max}


def answer_floor(c: ContentBundle) -> float:
    """Share of items a submitted assessment needs: lower when adaptive stopping is on."""
    rules = c.thresholds.adaptive
    base = c.thresholds.quality.min_answered_ratio
    if rules is None or not rules.enabled:
        return base
    return min(base, rules.min_items / len(c.questionnaire.items))


def posterior(c: ContentBundle, answers: Mapping[str, int]) -> dict[str, float]:
    rules = c.thresholds.adaptive
    sd = rules.answer_sd if rules else 0.25
    scale = c.questionnaire.scale
    levels = scale.max - scale.min + 1
    preds = _predictions(c)
    clean = _clean(c, answers)
    logp = {
        tid: sum(math.log(_answer_probs(row[i], levels, sd)[v - scale.min]) for i, v in clean.items())
        for tid, row in preds.items()
    }
    top = max(logp.values())
    ws = {tid: math.exp(lp - top) for tid, lp in logp.items()}
    total = sum(ws.values())
    return {tid: w / total for tid, w in ws.items()}


def _best_item(c: ContentBundle, post: Mapping[str, float], candidates: Sequence[str]) -> str:
    rules = c.thresholds.adaptive
    sd = rules.answer_sd if rules else 0.25
    scale = c.questionnaire.scale
    levels = scale.max - scale.min + 1
    preds = _predictions(c)
    prior_h = _entropy(list(post.values()))
    best, best_gain = candidates[0], -1.0
    for item in candidates:  # content order, so ties go to the earlier item
        lik = {tid: _answer_probs(preds[tid][item], levels, sd) for tid in post}
        expected_h = 0.0
        for a in range(levels):
            joint = {tid: post[tid] * lik[tid][a] for tid in post}
            pa = sum(joint.values())
            if pa > 0:
                expected_h += pa * _entropy([v / pa for v in joint.values()])
        gain = prior_h - expected_h
        if gain > best_gain + 1e-12:
            best, best_gain = item, gain
    return best


def _leader(c: ContentBundle, answers: Mapping[str, int]) -> tuple[str | None, str]:
    """The rule engine's leading type and classification kind for these answers."""
    r = score(c, answers, min_answered_ratio=0.0)
    if r.classification.types:
        return r.classification.types[0], r.classification.kind
    return (r.matches[0].type_id if r.matches else None), r.classification.kind


def next_step(c: ContentBundle, answers: Mapping[str, int], order: Sequence[str] = ()) -> AdaptiveStep:
    """What to ask next. ``order`` is the sequence the items were answered in (for the stability rule);
    answered items missing from it are treated as asked earliest."""
    items = [i.id for i in c.questionnaire.items]
    clean = _clean(c, answers)
    unanswered = [i for i in items if i not in clean]
    rules = c.thresholds.adaptive
    n = len(clean)

    if not unanswered:
        return _step(c, None, max(posterior(c, clean).values()), n, "all_items")
    if rules is None or not rules.enabled:
        return _step(c, unanswered[0], 0.0, n, "fixed_order")

    post = posterior(c, clean)
    confidence = max(post.values())
    if n >= rules.min_items and _settled(c, clean, order, post, rules.stable_for):
        quality_items = [i for i in items if any(i in pair for pair in c.thresholds.quality.opposite_pairs)]
        missing = [i for i in quality_items if i not in clean]
        if missing:
            return _step(c, _best_item(c, post, missing), confidence, n, "quality_items")
        uncovered = _uncovered_facet_items(c, clean)
        if uncovered:
            return _step(c, _best_item(c, post, uncovered), confidence, n, "facet_coverage")
        return _step(c, None, confidence, n, "settled")
    return _step(c, _best_item(c, post, unanswered), confidence, n, "most_informative")


def _uncovered_facet_items(c: ContentBundle, clean: Mapping[str, int]) -> list[str]:
    """Unanswered items that would measure a facet no answer has touched yet (content order)."""
    weights = c.weights.items
    covered = {f for i in clean for f, w in weights[i].facet.items() if w}
    missing = set(c.facets) - covered
    return [
        i.id
        for i in c.questionnaire.items
        if i.id not in clean and any(w and f in missing for f, w in weights[i.id].facet.items())
    ]


def _settled(
    c: ContentBundle,
    clean: Mapping[str, int],
    order: Sequence[str],
    post: Mapping[str, float],
    stable_for: int,
) -> bool:
    top, kind = _leader(c, clean)
    if top is None or kind != "clear" or max(post, key=lambda t: post[t]) != top:
        return False
    seq = [i for i in order if i in clean]
    seq = [i for i in clean if i not in seq] + list(dict.fromkeys(seq))
    for j in range(1, stable_for):
        if len(seq) - j <= 0:
            return False
        prefix = {i: clean[i] for i in seq[: len(seq) - j]}
        if _leader(c, prefix)[0] != top:
            return False
    return True
