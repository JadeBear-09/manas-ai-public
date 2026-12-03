from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from manas_ai.app import create_app
from manas_ai.config import Settings
from manas_ai.content.loader import ContentBundle, load_content

CONTENT_DIR = Path(__file__).resolve().parents[2] / "content"


@pytest.fixture(scope="session")
def content() -> ContentBundle:
    return load_content(CONTENT_DIR)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        content_dir=CONTENT_DIR,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        llm_provider="template",
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c


def answers_for(content: ContentBundle, value: int) -> dict[str, int]:
    return {i.id: value for i in content.questionnaire.items}


CONSENT = {"age_confirmed": True, "accepted": True}
