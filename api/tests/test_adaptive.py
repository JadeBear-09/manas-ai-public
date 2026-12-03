from __future__ import annotations

import dataclasses
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from manas_ai.app import create_app
from manas_ai.config import Settings
from manas_ai.content.loader import ContentBundle
from manas_ai.scoring.adaptive import next_step, posterior
from manas_ai.scoring.engine import score
from manas_ai.scoring.identifiability import ideal_answers

from .conftest import CONSENT, CONTENT_DIR

# Adaptive is off in content. This module overrides the `content` and `client` fixtures with
# adaptive switched on, so the code stays correct for when it returns with pilot data.


@pytest.fixture(scope="module")
def content(content: ContentBundle) -> ContentBundle:
    on = content.thresholds.adaptive.model_copy(update={"enabled": True})
    return dataclasses.replace(content, thresholds=content.thresholds.model_copy(update={"adaptive": on}))


@pytest.fixture
def client(tmp_path: Path, settings: Settings) -> Iterator[TestClient]:
    content_dir = tmp_path / "content"
    shutil.copytree(CONTENT_DIR, content_dir)
    thresholds = content_dir / "scoring" / "thresholds.yaml"
    text = thresholds.read_text()
    assert "adaptive:\n  enabled: false" in text
    thresholds.write_text(text.replace("adaptive:\n  enabled: false", "adaptive:\n  enabled: true"))
    with TestClient(create_app(settings.model_copy(update={"content_dir": content_dir}))) as c:
        yield c


def run(content, truth):
    answers, order = {}, []
    while True:
        step = next_step(content, answers, order)
        if step.done:
            return answers, order, step
        assert step.next_item not in answers, "an item was asked twice"
        answers[step.next_item] = truth[step.next_item]
        order.append(step.next_item)


def test_first_question_is_deterministic(content):
    a, b = next_step(content, {}), next_step(content, {})
    assert a.next_item == b.next_item and not a.done


def test_ideal_types_stop_early_with_the_full_result(content):
    rules = content.thresholds.adaptive
    pair_items = {i for pair in content.thresholds.quality.opposite_pairs for i in pair}
    early = 0
    for t in content.types.types:
        truth = ideal_answers(content, t)
        asked, order, step = run(content, truth)
        assert len(asked) >= rules.min_items
        assert pair_items <= asked.keys(), "quality-check items must always be asked"
        full_facets = score(content, truth).facets.keys()
        assert score(content, asked, min_answered_ratio=0.0).facets.keys() == full_facets, (
            "every facet measured"
        )
        early += len(asked) < len(truth)
        # Top match, as in the identifiability check (an ideal profile can trip the straight-lining flag).
        full = score(content, truth).matches[0].type_id
        short = score(content, asked, min_answered_ratio=0.0).matches[0].type_id
        assert short == full == t.id
    assert early >= len(content.types.types) // 2


def test_posterior_favours_the_answering_type(content):
    t = content.types_by_id["aindra"]
    post = posterior(content, ideal_answers(content, t))
    assert max(post, key=post.get) == "aindra"


def test_disabled_means_fixed_order(content):
    off = content.thresholds.adaptive.model_copy(update={"enabled": False})
    c = dataclasses.replace(content, thresholds=content.thresholds.model_copy(update={"adaptive": off}))
    ids = [i.id for i in c.questionnaire.items]
    step = next_step(c, {ids[0]: 3})
    assert step.next_item == ids[1] and step.reason == "fixed_order"


def test_next_endpoint_and_short_submission(client, content):
    assert client.get("/api/content").json()["questionnaire"]["adaptive"] is True
    truth = ideal_answers(content, content.types_by_id["brahma"])
    answers, order = {}, []
    while True:
        res = client.post("/api/questionnaire/next", json={"answers": answers, "order": order})
        assert res.status_code == 200
        step = res.json()
        if step["done"]:
            break
        answers[step["next_item"]] = truth[step["next_item"]]
        order.append(step["next_item"])
    assert len(answers) < len(truth)
    created = client.post("/api/assessments", json={"answers": answers, "consent": CONSENT})
    assert created.status_code == 201
    assert created.json()["result"]["quality"]["answered_ratio"] < 1

    too_few = dict(list(answers.items())[: content.thresholds.adaptive.min_items - 1])
    assert client.post("/api/assessments", json={"answers": too_few, "consent": CONSENT}).status_code == 422


def test_progress_bar_is_never_full_before_the_end(content):
    truth = ideal_answers(content, content.types_by_id["rakshasa"])
    answers, order = {}, []
    while True:
        step = next_step(content, answers, order)
        if step.done:
            assert step.progress == 1.0
            break
        assert step.progress <= min(0.95, len(answers) / content.thresholds.adaptive.min_items)
        answers[step.next_item] = truth[step.next_item]
        order.append(step.next_item)


def test_content_has_adaptive_off_so_everyone_answers_every_item(settings: Settings):
    """Stopping early turned blends into single types, so the shipped content asks all items."""
    with TestClient(create_app(settings)) as c:
        bundle = c.get("/api/content").json()
        assert bundle["questionnaire"]["adaptive"] is False
        ids = [i["id"] for i in bundle["questionnaire"]["items"]]
        step = c.post("/api/questionnaire/next", json={"answers": {ids[0]: 3}, "order": [ids[0]]}).json()
        assert step["next_item"] == ids[1]
