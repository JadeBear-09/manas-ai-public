"""Grounded explanations and Q&A.

Flow: engine result → passages (retriever) → prompt (content/prompts) → model → guardrails.
If no model is configured, the model fails, or its output fails a guardrail, the answer is
built from content templates, so the user always gets something correct and cited.
"""

from __future__ import annotations

import logging
import re
import threading
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from ..config import Settings
from ..content.loader import ContentBundle
from ..content.schemas import Passage
from ..knowledge.retriever import Retriever
from ..safety.guardrails import asks_for_treatment, asks_to_harm, check_output, is_distress, is_on_topic
from ..scoring.models import AssessmentResult
from .providers import LLMError, LLMProvider

log = logging.getLogger(__name__)

Source = Literal["model", "template", "safety"]
ChatMode = Literal["result", "general"]
"""``result``: about the person's own result. ``general``: Ayurveda in general; the result is not sent."""

# AyurParam's prompt format uses these tags; a question containing them could break out of its turn.
_PROMPT_TAGS = re.compile(r"</?\s*(context|user|assistant|system|actual_response)\b[^>]*>", re.IGNORECASE)


_REF_TAGS = re.compile(r"\s*\[ref:[^\]]*\]")

HISTORY_QUESTION_CHARS = {"en": 200, "hi": 120}
HISTORY_ANSWER_CHARS = {"en": 400, "hi": 250}
HISTORY_CHARS = {"en": 1000, "hi": 500}
"""Earlier turns share AyurParam's 2048-token window with the passages, so they are clipped, and the oldest
questions are dropped past a total budget. Devanagari costs more tokens per character, as for passages.
The Modal server rejects an over-long prompt, which would turn the answer into the template."""


class ChatTurn(BaseModel):
    """One earlier turn of an Ask thread, as the web sends it back. Untrusted: see ``_thread``."""

    q: str = Field(max_length=1000)
    a: str = Field(default="", max_length=4000)


class Answer(BaseModel):
    text: str
    citations: list[str]
    passages: list[str]
    source: Source
    notes: list[str] = []


def _fill(template: str, **values: str) -> str:
    # Plain replacement, so braces inside content never break formatting.
    for key, value in values.items():
        template = template.replace("{" + key + "}", value)
    return template


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def describe_result(c: ContentBundle, r: AssessmentResult, lang: str) -> str:
    """One line, in the answer language, built from content names only."""
    cls = r.classification
    guna_names = {g.id: g.name.get(lang, g.id) for g in c.dimensions.gunas}
    facet_names = {f.id: f.name.get(lang, f.id) for f in c.dimensions.facets}
    types = [c.types_by_id[t] for t in cls.types]
    top_facets = sorted(r.facets.items(), key=lambda kv: kv[1], reverse=True)[:3]
    return _fill(
        c.prompts.result_line[lang],
        # Each type carries its Guna, e.g. "Aindra (Sattva)", so the model cannot mislabel it.
        types=" / ".join(f"{getattr(t.name, lang, t.name.en)} ({guna_names[t.guna]})" for t in types) or "-",
        kind=c.prompts.kind_names[lang][cls.kind],
        gunas=", ".join(f"{guna_names[g.guna]} {g.percent}%" for g in r.gunas),
        facets=", ".join(facet_names[f] for f, _ in top_facets),
        summary=" ".join(t.summary.get(lang, "") for t in types),
    )


def allowed_claims(c: ContentBundle, r: AssessmentResult, mode: ChatMode) -> tuple[set[str], set[str]]:
    """The Gunas and types an answer may tell the person they have: the result's dominant Guna(s), its
    type(s) and their Gunas. In general mode the model wasn't told the result, so nothing."""
    if mode == "general":
        return set(), set()
    types = set(r.classification.types)
    return set(r.dominant_gunas) | {c.types_by_id[t].guna for t in types}, types


MAX_PASSAGE_CHARS = {"en": 500, "hi": 300}
"""AyurParam has a 2048-token window, so each passage's meaning is clipped for the prompt.
Devanagari costs more tokens per character, so Hindi gets a tighter budget."""


def format_passages(passages: list[Passage], lang: str) -> str:
    lines = []
    for p in passages:
        meaning = p.translation.get(lang) or p.translation.get("en", "")
        limit = MAX_PASSAGE_CHARS.get(lang, 400)
        if len(meaning) > limit:
            meaning = meaning[:limit].rsplit(" ", 1)[0] + " …"
        lines.append(f"[ref:{p.id}] ({p.text_name} {p.chapter}.{p.verse}) {meaning}")
    return "\n".join(lines)


class Explainer:
    def __init__(self, content: ContentBundle, settings: Settings, provider: LLMProvider | None) -> None:
        self.c = content
        self.settings = settings
        self.provider = provider
        self.retriever = Retriever(content)
        self._calls_lock = threading.Lock()
        now = datetime.now(UTC)
        self._calls_day, self._calls_today = now.date(), 0
        self._calls_hour, self._calls_this_hour = now.replace(minute=0, second=0, microsecond=0), 0

    # ── template answers ──
    def _template_explanation(self, r: AssessmentResult, lang: str, passages: list[Passage]) -> Answer:
        c = self.c
        cls = r.classification
        tr = c.i18n.get(lang, {}).get("result", {})
        names = [c.types_by_id[t].name.model_dump().get(lang, c.types_by_id[t].name.en) for t in cls.types]
        headline = _fill(str(tr.get(f"headline_{cls.kind}", "")), types=" / ".join(names))
        summary = " ".join(c.types_by_id[t].summary.get(lang, "") for t in cls.types)
        ref = passages[0] if passages else None
        top = max(r.gunas, key=lambda g: g.share).guna
        top_name = next(g.name.get(lang, g.id) for g in c.dimensions.gunas if g.id == top)
        template = (
            c.prompts.template_explanation_unclear
            if cls.kind == "unclear"
            else c.prompts.template_explanation
        )
        text = _fill(
            template[lang],
            headline=headline,
            summary=summary,
            passage=(ref.translation.get(lang, "") if ref else ""),
            ref=(ref.id if ref else ""),
            top_guna=top_name,
        )
        return Answer(
            text=text.strip(),
            citations=[ref.id] if ref else [],
            passages=[p.id for p in passages],
            source="template",
        )

    def _template_answer(self, lang: str, passages: list[Passage]) -> Answer:
        tr = self.c.i18n.get(lang, {}).get("chat", {})
        if not passages:
            return Answer(text=str(tr.get("no_passages", "")), citations=[], passages=[], source="template")
        lines = [str(tr.get("from_texts", ""))]
        for p in passages[:2]:
            lines.append(f"• {p.translation.get(lang, '')} [ref:{p.id}]")
        return Answer(
            text="\n".join(lines),
            citations=[p.id for p in passages[:2]],
            passages=[p.id for p in passages],
            source="template",
        )

    # ── Ask threads ──
    def _thread(self, history: list[ChatTurn]) -> list[ChatTurn]:
        """The earlier turns that may reach retrieval and the model. History comes from the client, so a
        turn whose question the safety checks would have stopped is dropped (a forged thread can't carry
        one to the model), and prompt tags are stripped from both sides."""
        n = max(self.settings.chat_thread_questions - 1, 0)
        kept = []
        for t in history[-n:] if n else []:
            q = _PROMPT_TAGS.sub(" ", t.q).strip()
            if not q or is_distress(self.c, q) or asks_to_harm(self.c, q) or asks_for_treatment(self.c, q):
                continue
            kept.append(ChatTurn(q=q, a=_PROMPT_TAGS.sub(" ", t.a).strip()))
        return kept

    def _format_thread(self, thread: list[ChatTurn], lang: str) -> str:
        """Every earlier question, and only the last answer: AyurParam is small, and older answers would
        crowd out the passages. Citation tags are removed so the model only cites passages it was given."""
        pr = self.c.prompts
        q_limit = HISTORY_QUESTION_CHARS.get(lang, 200)
        questions = [_fill(pr.history_question[lang], q=_clip(t.q, q_limit)) for t in thread]
        last = _clip(_REF_TAGS.sub("", thread[-1].a), HISTORY_ANSWER_CHARS.get(lang, 400))
        answer = [_fill(pr.history_answer[lang], a=last)] if last else []
        budget = HISTORY_CHARS.get(lang, 1000)
        while len(questions) > 1 and sum(len(x) for x in [*questions, *answer]) > budget:
            questions.pop(0)
        return "\n".join([*questions, *answer])

    # ── model call with guardrails ──
    def _take_model_call(self) -> str | None:
        """Count one model call against the hourly and daily limits. Returns the note to report when
        a limit is used up (the hourly one stops a single burst from spending the whole day)."""
        now = datetime.now(UTC)
        hour = now.replace(minute=0, second=0, microsecond=0)
        with self._calls_lock:
            if self._calls_day != now.date():
                self._calls_day, self._calls_today = now.date(), 0
            if self._calls_hour != hour:
                self._calls_hour, self._calls_this_hour = hour, 0
            if self._calls_today >= self.settings.llm_daily_call_limit:
                return "model_daily_limit"
            if self._calls_this_hour >= self.settings.llm_hourly_call_limit:
                return "model_hourly_limit"
            self._calls_today += 1
            self._calls_this_hour += 1
            return None

    def _ask_model(
        self,
        r: AssessmentResult,
        question: str,
        lang: str,
        passages: list[Passage],
        user_question: str = "",
        mode: ChatMode = "result",
    ) -> tuple[Answer | None, list[str]]:
        if self.provider is None:
            return None, ["no_model_configured"]
        if mode == "general":
            # The person's result is deliberately left out, so nothing about them reaches the model.
            context = _fill(self.c.prompts.context_general[lang], passages=format_passages(passages, lang))
        else:
            context = _fill(
                self.c.prompts.context[lang],
                result=describe_result(self.c, r, lang),
                passages=format_passages(passages, lang),
            )
        limit = self._take_model_call()
        if limit:
            log.warning("model call limit reached: %s", limit)
            return None, [limit]
        try:
            text = self.provider.generate(context, question)
        except LLMError as exc:
            log.warning("model unavailable: %s", exc)
            # The raw message can contain the model endpoint URL, so it stays in the server log.
            detail = f":{str(exc)[:300]}" if self.settings.expose_model_errors else ""
            return None, [f"model_error{detail}"]
        allowed_gunas, allowed_types = allowed_claims(self.c, r, mode)
        check = check_output(
            self.c,
            text,
            {p.id for p in passages},
            lang,
            question=user_question,
            allowed_gunas=allowed_gunas,
            allowed_types=allowed_types,
        )
        if not check.ok:
            log.info("model output rejected: %s", check.problems)
            return None, check.problems
        answer = Answer(
            text=text,
            citations=check.citations,
            passages=[p.id for p in passages],
            source="model",
            notes=check.warnings,
        )
        return answer, []

    # ── public API ──
    def explain(self, r: AssessmentResult, lang: str, blocked: str | None = None) -> Answer:
        """``blocked`` names a limit the caller has hit; the answer then comes from the template."""
        passages = self.retriever.for_result(r)[: self.settings.retrieval_top_k]
        if r.classification.kind == "unclear":
            return self._template_explanation(r, lang, passages)
        if blocked:
            answer, problems = None, [blocked]
        else:
            answer, problems = self._ask_model(r, self.c.prompts.explain[lang], lang, passages)
        if answer:
            return answer
        fallback = self._template_explanation(r, lang, passages)
        fallback.notes = problems
        return fallback

    def chat(
        self,
        r: AssessmentResult,
        question: str,
        lang: str,
        blocked: str | None = None,
        mode: ChatMode = "result",
        history: list[ChatTurn] | None = None,
    ) -> Answer:
        """Checks run in this order, and the first four never reach the model: distress, harm to others,
        treatment questions, off-topic questions. Then retrieval, the model and its output checks.

        ``history`` holds the earlier turns of this Ask thread. The safety checks always judge the
        new question on its own; the thread only lets a follow-up such as "what about at night?" count as
        on topic, steers retrieval, and is shown to the model."""
        s = self.c.safety
        thread = self._thread(history or [])
        if is_distress(self.c, question):
            return Answer(text=s.distress_message[lang], citations=[], passages=[], source="safety")
        if asks_to_harm(self.c, question):
            return Answer(text=s.harm_message[lang], citations=[], passages=[], source="safety")
        if asks_for_treatment(self.c, question):
            return Answer(text=s.refusal_message[lang], citations=[], passages=[], source="safety")
        if not is_on_topic(self.c, question) and not any(is_on_topic(self.c, t.q) for t in thread):
            return Answer(
                text=s.off_topic_message[lang],
                citations=[],
                passages=[],
                source="template",
                notes=["off_topic"],
            )
        # A follow-up often has no keyword of its own, so the thread's earlier questions join the search
        # query: all of them, since "why is that?" after "and at night?" names no topic either. A new topic
        # still wins on its own words. Answers never join: they are model text sent back by the client.
        query = " ".join([*(t.q for t in thread), question])
        if mode == "general":
            hits = [h.passage for h in self.retriever.search(query, k=self.settings.retrieval_top_k)]
            grounding: list[Passage] = []
            if not hits:
                # Nothing in the corpus to ground an answer on, and no result to fall back to.
                return self._template_answer(lang, [])
        else:
            hits, grounding = self.retriever.for_question(r, query, k=self.settings.retrieval_top_k)
        passages = [*hits, *grounding]
        asked = _PROMPT_TAGS.sub(" ", question).strip()[:1000]
        question_turn = _fill(self.c.prompts.chat[lang], question=asked)
        if thread:
            question_turn = _fill(
                self.c.prompts.chat_followup[lang],
                history=self._format_thread(thread, lang),
                question=question_turn,
            )
        if blocked:
            answer, problems = None, [blocked]
        else:
            answer, problems = self._ask_model(
                r, question_turn, lang, passages, user_question=asked, mode=mode
            )
        if answer:
            return answer
        fallback = self._template_answer(lang, hits or grounding[:1])
        fallback.passages = [p.id for p in passages]
        fallback.notes = problems
        return fallback
