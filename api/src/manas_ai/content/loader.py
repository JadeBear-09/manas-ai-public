"""Load every content file into one immutable :class:`ContentBundle`."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any, TypeVar

import yaml
from pydantic import BaseModel

from .schemas import (
    CorpusFile,
    Dimensions,
    Manifest,
    Passage,
    Portrait,
    PrakritiType,
    PromptSet,
    Questionnaire,
    Recommendations,
    Safety,
    Thresholds,
    Types,
    Weights,
)

M = TypeVar("M", bound=BaseModel)


class ContentError(Exception):
    """Raised when content cannot be loaded or fails validation."""


def _read_yaml(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as fh:
            return yaml.safe_load(fh)
    except FileNotFoundError as exc:
        raise ContentError(f"missing content file: {path}") from exc
    except yaml.YAMLError as exc:
        raise ContentError(f"invalid YAML in {path}: {exc}") from exc


def _load(path: Path, model: type[M]) -> M:
    try:
        return model.model_validate(_read_yaml(path))
    except ContentError:
        raise
    except Exception as exc:  # pydantic.ValidationError and friends
        raise ContentError(f"{path}: {exc}") from exc


@dataclass(frozen=True)
class ContentBundle:
    root: Path
    manifest: Manifest
    dimensions: Dimensions
    questionnaire: Questionnaire
    weights: Weights
    types: Types
    thresholds: Thresholds
    portrait: Portrait
    corpus: list[Passage]
    recommendations: Recommendations
    safety: Safety
    prompts: PromptSet
    i18n: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def version(self) -> str:
        return self.manifest.content_version

    @cached_property
    def types_by_id(self) -> dict[str, PrakritiType]:
        return {t.id: t for t in self.types.types}

    @cached_property
    def passages_by_id(self) -> dict[str, Passage]:
        return {p.id: p for p in self.corpus}

    @cached_property
    def gunas(self) -> list[str]:
        return [g.id for g in self.dimensions.gunas]

    @cached_property
    def facets(self) -> list[str]:
        return [f.id for f in self.dimensions.facets]


def load_content(root: str | Path) -> ContentBundle:
    root = Path(root)
    if not root.is_dir():
        raise ContentError(f"content directory not found: {root}")

    corpus: list[Passage] = []
    for path in sorted((root / "corpus").glob("*.yaml")):
        corpus.extend(_load(path, CorpusFile).passages)

    prompt_dir = root / "prompts"
    try:
        raw_prompts = _read_yaml(prompt_dir / "prompts.yaml")
        template = _read_yaml(prompt_dir / "template.yaml")
        raw_prompts["template_explanation"] = template["explanation"]
        raw_prompts["template_explanation_unclear"] = template["explanation_unclear"]
        prompts = PromptSet.model_validate(raw_prompts)
    except ContentError:
        raise
    except Exception as exc:
        raise ContentError(f"prompts incomplete in {prompt_dir}: {exc}") from exc

    i18n: dict[str, dict[str, Any]] = {}
    for path in sorted((root / "i18n").glob("*.yaml")):
        i18n[path.stem] = _read_yaml(path)

    return ContentBundle(
        root=root,
        manifest=_load(root / "manifest.yaml", Manifest),
        dimensions=_load(root / "scoring" / "dimensions.yaml", Dimensions),
        questionnaire=_load(root / "questionnaire" / "items.yaml", Questionnaire),
        weights=_load(root / "scoring" / "weights.yaml", Weights),
        types=_load(root / "scoring" / "types.yaml", Types),
        thresholds=_load(root / "scoring" / "thresholds.yaml", Thresholds),
        portrait=_load(root / "scoring" / "portrait.yaml", Portrait),
        corpus=corpus,
        recommendations=_load(root / "recommendations" / "recommendations.yaml", Recommendations),
        safety=_load(root / "safety" / "safety.yaml", Safety),
        prompts=prompts,
        i18n=i18n,
    )
