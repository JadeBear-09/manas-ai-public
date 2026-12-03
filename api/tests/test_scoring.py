import pytest

from manas_ai.scoring.engine import IncompleteAnswers, _weighted, score
from manas_ai.scoring.identifiability import ideal_answers

from .conftest import answers_for


def test_formula_matches_proposal():
    # G = Σ|w|·x' / Σ|w|, with x' = 1 − x for negative weights
    xs = {"a": 1.0, "b": 0.25, "c": 0.0}
    weights = {"a": 1.0, "b": 0.5, "c": -0.5}
    expected = (1.0 * 1.0 + 0.5 * 0.25 + 0.5 * 1.0) / 2.0
    assert _weighted(xs, weights) == pytest.approx(expected)


def test_scores_are_deterministic_and_bounded(content):
    t = content.types_by_id["yamya"]
    a = score(content, ideal_answers(content, t))
    b = score(content, ideal_answers(content, t))
    assert a == b
    assert all(0 <= g.score <= 1 for g in a.gunas)
    assert sum(g.share for g in a.gunas) == pytest.approx(1, abs=1e-3)


def test_straight_lining_is_never_forced_into_a_type(content):
    result = score(content, answers_for(content, 4))
    assert result.classification.kind == "unclear"
    assert "straight_lining" in result.quality.flags


def test_too_few_answers_rejected(content):
    partial = dict(list(answers_for(content, 3).items())[:5])
    with pytest.raises(IncompleteAnswers):
        score(content, partial)


def test_contradictory_answers_flagged(content):
    answers = ideal_answers(content, content.types_by_id["brahma"])
    for a, b in content.thresholds.quality.opposite_pairs:
        answers[a] = answers[b] = 5
    result = score(content, answers)
    assert "inconsistent" in result.quality.flags
    assert result.classification.kind == "unclear"


def test_trace_explains_each_guna(content):
    result = score(content, ideal_answers(content, content.types_by_id["rakshasa"]))
    assert set(result.trace) == {"sattva", "rajas", "tamas"}
    assert result.dominant_gunas[0] == "rajas"
    assert all(len(v) <= 3 for v in result.trace.values())


def test_too_fast_flag(content):
    answers = ideal_answers(content, content.types_by_id["arsha"])
    result = score(content, answers, {k: 0.3 for k in answers})
    assert "too_fast" in result.quality.flags


def test_random_clicking_rarely_gets_a_clear_type(content):
    import random

    rng = random.Random(0)
    ids = [i.id for i in content.questionnaire.items]
    clear = sum(
        score(content, {i: rng.randint(1, 5) for i in ids}, dict.fromkeys(ids, 4.0)).classification.kind
        == "clear"
        for _ in range(300)
    )
    assert clear / 300 < 0.2


def test_noisy_true_profiles_still_resolve(content):
    import random

    rng = random.Random(0)
    resolved = 0
    for _ in range(300):
        t = rng.choice(content.types.types)
        answers = {
            k: max(1, min(5, v + (rng.choice([-1, 1]) if rng.random() < 0.3 else 0)))
            for k, v in ideal_answers(content, t).items()
        }
        resolved += score(content, answers).classification.kind != "unclear"
    assert resolved / 300 > 0.9
