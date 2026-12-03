import itertools
import random

from manas_ai.recommend.engine import Preferences, recommend
from manas_ai.scoring.engine import score
from manas_ai.scoring.identifiability import ideal_answers
from manas_ai.scoring.models import AssessmentResult, whole_percents
from manas_ai.scoring.portrait import describe

from .conftest import answers_for


def test_whole_percents_always_add_to_100():
    rng = random.Random(7)
    cases = [[1 / 3] * 3, [0.5, 0.5, 0.0], [0.333, 0.333, 0.334], [0, 0, 0]]
    cases += [[rng.random() for _ in range(3)] for _ in range(500)]
    for shares in cases:
        pct = whole_percents(shares)
        assert sum(pct) == (100 if sum(shares) else 0)
        for p, s in zip(pct, shares, strict=True):
            if sum(shares):
                assert abs(p - 100 * s / sum(shares)) < 1


def test_every_type_gets_whole_percentages(content):
    for t in content.types.types:
        r = score(content, ideal_answers(content, t))
        assert sum(g.percent for g in r.gunas) == 100
        top = max(r.gunas, key=lambda g: g.percent)
        assert top.guna in r.dominant_gunas


def test_old_stored_results_get_percentages(content):
    stored = score(content, ideal_answers(content, content.types_by_id["brahma"])).model_dump()
    for g in stored["gunas"]:
        del g["percent"]
    again = AssessmentResult.model_validate(stored)
    assert sum(g.percent for g in again.gunas) == 100


def test_portrait_follows_the_scores(content):
    for t in content.types.types:
        r = score(content, ideal_answers(content, t))
        keys = describe(content, r)
        if r.quality.flags:  # e.g. Kaubera's ideal answers look like straight-lining
            assert keys is None
            continue
        assert keys is not None
        _assert_consistent(content, r, keys)


def _assert_consistent(content, r, keys):
    """The lines never contradict the scores, the headline type, or each other."""
    p = content.portrait
    # every Guna the result rests on is named, so the headline type's Guna is always in the lead line
    assert keys.lead == r.dominant_gunas
    assert {content.types_by_id[t].guna for t in r.classification.types} <= set(keys.lead)
    assert len(keys.strengths) <= p.max_strengths and len(keys.growth) <= 1
    assert all(r.facets[f] >= p.strength_min and f in p.strengths for f in keys.strengths)
    assert all(r.facets[f] >= p.growth_min and f in p.growth for f in keys.growth)
    # the growth area is the highest one
    if keys.growth:
        assert all(r.facets[f] <= r.facets[keys.growth[0]] for f in p.growth if f in r.facets)
    else:
        assert all(r.facets.get(f, 0) < p.growth_min for f in p.growth)
    # no strength contradicts the growth area
    for s in keys.strengths:
        assert not set(p.conflicts.get(s, [])) & set(keys.growth), (s, keys.growth)
    # strongest first, and no stronger strength that fits was left out
    allowed = [f for f in p.strengths if not set(p.conflicts.get(f, [])) & set(keys.growth)]
    ranked = sorted((f for f in allowed if r.facets.get(f, 0) >= p.strength_min), key=lambda f: -r.facets[f])
    assert [r.facets[f] for f in keys.strengths] == [r.facets[f] for f in ranked[: p.max_strengths]]


def test_portrait_is_consistent_for_many_answer_sets(content):
    """Random and Guna-leaning answer sets, including ones where all three Gunas are close."""
    rng = random.Random(11)
    items = content.questionnaire.items
    weights = content.weights.items
    seen_three = seen_clash = 0
    for _ in range(1500):
        lean = rng.choice([None, "sattva", "rajas", "tamas"])
        answers = {}
        for i in items:
            w = weights[i.id].guna.get(lean, 0) if lean else 0
            base = 3 + 2 * w if lean else 3
            answers[i.id] = min(5, max(1, round(rng.gauss(base, 1.2))))
        r = score(content, answers)
        keys = describe(content, r)
        if keys is None:
            continue
        _assert_consistent(content, r, keys)
        seen_three += len(keys.lead) == 3
        seen_clash += any(
            set(against) & set(keys.growth) and r.facets.get(s, 0) >= content.portrait.strength_min
            for s, against in content.portrait.conflicts.items()
        )
    # the cases the fix is for really occurred
    assert seen_three and seen_clash


def test_growth_area_always_has_a_practice_in_the_plan(content):
    rules = content.recommendations.rules
    for t in content.types.types:
        r = score(content, ideal_answers(content, t))
        keys = describe(content, r)
        if r.quality.flags:  # e.g. Kaubera's ideal answers look like straight-lining
            assert keys is None
            continue
        plan = recommend(content, r)
        for f in keys.growth:
            fired = [x for x in rules if f in (x.when.facet_high or [])]
            assert any(set(x.recommend) & {s.id for s in plan.selected} for x in fired), (t.id, f)


def test_no_portrait_for_unreliable_answers(content):
    r = score(content, answers_for(content, 4))
    assert r.quality.flags
    assert describe(content, r) is None


def test_every_plan_has_a_mudra(content):
    for t, conditions in itertools.product(content.types.types, ([], ["pregnancy", "hypertension"])):
        r = score(content, ideal_answers(content, t))
        plan = recommend(content, r, Preferences(conditions=conditions))
        assert plan.by_category.get("mudra"), t.id
