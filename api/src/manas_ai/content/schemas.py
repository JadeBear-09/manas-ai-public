"""Pydantic schemas for every file under ``content/``.

The schemas describe shape only. Cross-file rules (every item has weights, every type cites a
corpus passage, every language is present...) live in :mod:`manas_ai.content.validate`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["draft", "reviewed", "validated"]
Localized = dict[str, str]
"""Text keyed by language code, e.g. ``{"en": "...", "hi": "..."}``."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ── manifest ────────────────────────────────────────────────────────────────────────────
class Manifest(Strict):
    name: str
    content_version: str
    languages: list[str]
    default_language: str
    validated: bool
    notice: Localized


# ── dimensions ──────────────────────────────────────────────────────────────────────────
class Guna(Strict):
    id: str
    name: Localized
    gist: Localized


class Domain(Strict):
    id: str
    name: Localized
    classical_term: str | None = None


class Facet(Strict):
    id: str
    name: Localized


class Dimensions(Strict):
    status: Status
    reviewed_by: str | None = None
    gunas: list[Guna]
    domains: list[Domain]
    facets: list[Facet]


PORTRAIT_LINES = (
    "co_dominant",
    "all_balanced",
    "strengths_two",
    "strengths_one",
    "strengths_none",
    "growth_one",
    "growth_none",
)
"""The fixed sentence templates in content/scoring/portrait.yaml."""


# ── portrait ("about you" lines) ───────────────────────────────────────────────────────
class Portrait(Strict):
    version: str
    status: Status
    reviewed_by: str | None = None
    strength_min: float = Field(ge=0, le=1)
    growth_min: float = Field(ge=0, le=1)
    max_strengths: int = Field(ge=0, le=3)
    lead: dict[str, Localized]
    """Keyed by Guna id."""
    co_dominant: Localized
    """Two Gunas within the co-dominant margin; ``{a}`` and ``{b}`` are their names."""
    all_balanced: Localized
    """All three within the margin; ``{a}``, ``{b}``, ``{c}``."""
    strengths_two: Localized
    strengths_one: Localized
    strengths_none: Localized
    growth_one: Localized
    growth_none: Localized
    strengths: dict[str, Localized]
    """Facet id → short phrase, for facets that read as strengths."""
    growth: dict[str, Localized]
    """Facet id → short phrase, for facets that read as areas to work on."""
    conflicts: dict[str, list[str]] = {}
    """Strength facet → growth facets it would contradict; such a strength is not named with them."""


# ── questionnaire ───────────────────────────────────────────────────────────────────────
class ScaleLabel(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)
    value: int


class Scale(Strict):
    id: str
    min: int
    max: int
    labels: list[ScaleLabel]


class Item(Strict):
    id: str
    domain: str
    text: Localized


class Questionnaire(Strict):
    version: str
    status: Status
    reviewed_by: str | None = None
    scale: Scale
    instruction: Localized
    break_every: int = Field(default=0, ge=0)
    items: list[Item]


class ItemWeights(Strict):
    guna: dict[str, float]
    facet: dict[str, float]


class Weights(Strict):
    version: str
    status: Status
    reviewed_by: str | None = None
    items: dict[str, ItemWeights]


class TypeName(Strict):
    en: str
    hi: str
    sa: str
    iast: str


class PrakritiType(Strict):
    id: str
    guna: str
    name: TypeName
    classical_ref: str
    traits: list[str]
    profile: dict[str, float]
    summary: Localized
    status: Status


class Types(Strict):
    version: str
    status: Status
    reviewed_by: str | None = None
    types: list[PrakritiType]


class GunaRules(Strict):
    co_dominant_margin: float = Field(ge=0, le=1)


class TypeMatchRules(Strict):
    clear_min_similarity: float = Field(ge=0, le=1)
    clear_min_margin: float = Field(ge=0, le=1)
    mixed_min_similarity: float = Field(ge=0, le=1)
    salient_high: float = Field(ge=0, le=1)
    salient_low: float = Field(ge=0, le=1)
    salient_weight: float = Field(ge=1)


class QualityRules(Strict):
    straightline_max_same_ratio: float = Field(ge=0, le=1)
    min_median_seconds_per_item: float = Field(ge=0)
    opposite_pairs: list[tuple[str, str]]
    max_inconsistent_pairs: int = Field(ge=0)
    min_answered_ratio: float = Field(ge=0, le=1)


class AdaptiveRules(Strict):
    enabled: bool = False
    min_items: int = Field(ge=1)
    stable_for: int = Field(ge=1)
    answer_sd: float = Field(gt=0, le=1)


class Thresholds(Strict):
    version: str
    status: Status
    guna: GunaRules
    type_match: TypeMatchRules
    quality: QualityRules
    adaptive: AdaptiveRules | None = None


# ── corpus ──────────────────────────────────────────────────────────────────────────────
License = Literal["public-domain", "CC-BY-4.0", "CC-BY-SA-4.0", "CC-BY-NC-SA-4.0", "CC0", "team-original"]


class Passage(Strict):
    id: str
    text_name: str
    section: str
    chapter: str
    verse: str
    sanskrit: str
    transliteration: str
    translation: Localized
    translation_source: str
    sanskrit_source: str
    edition: str
    commentary: str | None = None
    license: License
    verification_status: Literal["unverified", "verified"]
    verified_by: str | None = None
    tags: list[str]


class CorpusFile(Strict):
    source_note: str
    passages: list[Passage]


# ── recommendations ─────────────────────────────────────────────────────────────────────
Category = Literal["ahara", "vihara", "yoga", "mudra", "achara", "sattva"]


class Recommendation(Strict):
    id: str
    category: Category
    title: Localized
    text: Localized
    why: Localized
    sources: list[str]
    contraindications: list[str] = []
    excludes_diets: list[str] = []
    status: Status


class RuleCondition(Strict):
    """All given fields must hold for the rule to fire. Empty condition = always."""

    guna_dominant: list[str] | None = None
    facet_high: list[str] | None = None
    facet_low: list[str] | None = None
    type_in: list[str] | None = None


class Rule(Strict):
    id: str
    when: RuleCondition
    recommend: list[str]
    priority: int = 0


class ConstraintOption(Strict):
    id: str
    label: Localized


class Recommendations(Strict):
    version: str
    status: Status
    reviewed_by: str | None = None
    facet_high_threshold: float
    facet_low_threshold: float
    max_per_category: int
    diets: list[ConstraintOption]
    conditions: list[ConstraintOption]
    library: list[Recommendation]
    rules: list[Rule]
    plan_days: int = Field(ge=1, le=30)
    plan_foundation: list[str]
    """Practices used to fill the day-by-day plan when the personal list is short."""


# ── safety ──────────────────────────────────────────────────────────────────────────────
class Helpline(Strict):
    name: Localized
    number: str
    detail: Localized
    url: str | None = None


class Attribution(Strict):
    """What counts as the model describing the person's Guna or type. Only the scoring engine assigns a
    result."""

    guna_terms: dict[str, dict[str, list[str]]]
    """Guna id → language → surface forms (English ones match at a word start)."""
    type_aliases: dict[str, list[str]] = {}
    """Type id → extra spellings, besides the id and the names in types.yaml."""
    guna_patterns: list[str]
    """Regexes with a ``{guna}`` placeholder."""
    type_patterns: list[str]
    """Regexes with a ``{type}`` placeholder."""


class Safety(Strict):
    version: str
    disclaimer: Localized
    helplines: list[Helpline]
    distress_message: Localized
    distress_terms: dict[str, list[str]]
    wellbeing_check: Localized
    harm_patterns: list[str]
    """Regexes for questions about harming others; a match gets harm_message and never reaches the model."""
    harm_message: Localized
    topic_terms: dict[str, list[str]]
    """Language → words that put a chat question on topic. English terms match at a word start."""
    off_topic_message: Localized
    refuse_question_terms: list[str]
    blocked_output_patterns: list[str]
    min_answer_words: int = Field(ge=1)
    prompt_leak_markers: list[str]
    required_script: dict[str, str]
    """Language → regex character class its answers must mostly be written in (e.g. Devanagari)."""
    min_script_ratio: float = Field(ge=0, le=1)
    repeat_phrase_words: int = Field(ge=2)
    """Length of the word run counted by the repetition check."""
    max_phrase_repeats: int = Field(ge=1)
    """An answer that repeats any such run more often than this is rejected as looping."""
    min_echo_chars: int = Field(ge=1)
    """A chat question at least this long, copied verbatim into the answer, means the model echoed it."""
    attribution: Attribution
    refusal_message: Localized


# ── prompts ─────────────────────────────────────────────────────────────────────────────
class PromptSet(Strict):
    context: Localized
    context_general: Localized
    """Context for "Ask AyurParam" mode: passages only, never the person's result."""
    explain: Localized
    chat: Localized
    chat_followup: Localized
    """User turn for a follow-up in an Ask thread. Placeholders: {history} {question}."""
    history_question: Localized
    """One earlier question of the thread inside {history}. Placeholder: {q}."""
    history_answer: Localized
    """The thread's last answer inside {history}. Placeholder: {a}."""
    result_line: Localized
    kind_names: dict[str, dict[str, str]]
    template_explanation: Localized
    template_explanation_unclear: Localized
    """Used when the result is unclear: no type is named, and the passage is the general one."""
