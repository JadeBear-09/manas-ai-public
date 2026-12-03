from manas_ai.recommend.engine import Preferences, recommend
from manas_ai.scoring.engine import score
from manas_ai.scoring.identifiability import ideal_answers


def plan_for(content, type_id, **prefs):
    result = score(content, ideal_answers(content, content.types_by_id[type_id]))
    return recommend(content, result, Preferences(**prefs))


def test_reactive_profile_gets_anger_practices(content):
    plan = plan_for(content, "rakshasa")
    ids = {s.id for s in plan.selected}
    assert "ACH-PAUSE" in ids


def test_contraindicated_practices_removed(content):
    plan = plan_for(content, "vanaspatya", conditions=["hypertension", "pregnancy"])
    ids = {s.id for s in plan.selected} | set(plan.days)
    assert "YOG-SURYA" not in ids and "YOG-BHASTRIKA" not in ids
    assert any(e.id == "YOG-SURYA" for e in plan.excluded)


def test_plan_has_seven_distinct_days(content):
    plan = plan_for(content, "brahma")
    assert len(plan.days) == content.recommendations.plan_days
    assert len(set(plan.days)) == len(plan.days)


def test_category_cap(content):
    plan = plan_for(content, "shakuna")
    cap = content.recommendations.max_per_category
    assert all(len(v) <= cap for v in plan.by_category.values())
