"""FastAPI application. Run with ``uvicorn manas_ai.app:app``."""

from __future__ import annotations

import hmac
import logging
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .content.loader import ContentBundle, load_content
from .content.schemas import PORTRAIT_LINES
from .content.validate import validate
from .db import AssessmentRecord, Database
from .limits import WindowLimiter
from .llm.explain import Answer, ChatMode, ChatTurn, Explainer
from .llm.providers import LLMError, build_provider
from .recommend.engine import Plan, Preferences, recommend
from .scoring.adaptive import AdaptiveStep, answer_floor, next_step
from .scoring.engine import IncompleteAnswers, score
from .scoring.models import AssessmentResult
from .scoring.portrait import PortraitKeys, describe

log = logging.getLogger("manas_ai")

CONSENT_VERSION = "2026-11-29.2"  # adds the model-host and retention lines
# Headers the web app's proxy (web/src/middleware.ts) adds to every /api request.
PROXY_HEADER = "x-manas-proxy"
CLIENT_IP_HEADER = "x-manas-client-ip"
HOUR, DAY = 3600, 86400
# Upper bound on answer and timing entries per request (the questionnaire has far fewer items);
# unknown ids are dropped before anything is stored.
MAX_ITEMS = 200


# ── request / response models ───────────────────────────────────────────────────────────
class Consent(BaseModel):
    age_confirmed: bool
    accepted: bool
    version: str = CONSENT_VERSION


class AssessmentIn(BaseModel):
    answers: dict[str, int] = Field(max_length=MAX_ITEMS)
    seconds: dict[str, float] | None = Field(default=None, max_length=MAX_ITEMS)
    language: str = Field(default="en", max_length=8)
    consent: Consent
    preferences: Preferences = Preferences()
    wellbeing_low: bool | None = None


class AssessmentOut(BaseModel):
    id: str
    language: str
    result: AssessmentResult
    plan: Plan
    portrait: PortraitKeys | None = None
    show_support: bool
    """True when the wellbeing check-in suggests offering helplines first."""


class QuestionIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    language: str = Field(default="en", max_length=8)
    mode: ChatMode = "result"
    # Earlier turns of this Ask thread, oldest first, sent back by the web (nothing is stored server-side).
    # The endpoint caps it at chat_thread_questions - 1; this bound only stops oversized bodies.
    history: list[ChatTurn] = Field(default_factory=list, max_length=50)


class NextIn(BaseModel):
    """Answers so far and the order they were given in. Nothing here is stored or logged."""

    answers: dict[str, int] = Field(default_factory=dict, max_length=MAX_ITEMS)
    order: list[str] = Field(default_factory=list, max_length=MAX_ITEMS)


class LanguageIn(BaseModel):
    language: str = Field(default="en", max_length=8)


# ── app state ───────────────────────────────────────────────────────────────────────────
class State:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.content: ContentBundle = load_content(settings.content_dir)
        problems = validate(self.content)
        if problems:
            raise RuntimeError("content is invalid; run `manas-content`:\n" + "\n".join(problems))
        self.db = Database(settings.database_url)
        self.db.create_all()
        self.explainer = Explainer(self.content, settings, build_provider(settings))
        # Model explanations are cached per (assessment, language): a result's explanation never
        # changes, and the free GPU tier has a small daily quota.
        self.explanations: OrderedDict[tuple[str, str], Answer] = OrderedDict()
        # Chat questions asked per assessment (in memory, so a restart resets them; oldest dropped first).
        self.chat_counts: OrderedDict[str, int] = OrderedDict()
        self.new_per_visitor = WindowLimiter(settings.assessments_per_visitor_per_hour, HOUR)
        self.new_per_day = WindowLimiter(settings.assessments_per_day, DAY)
        self.model_per_visitor = WindowLimiter(settings.model_calls_per_visitor_per_hour, HOUR)
        self.steps_per_visitor = WindowLimiter(settings.adaptive_steps_per_visitor_per_hour, HOUR)
        # One warm-up per window for everyone (not per visitor): it only starts the shared GPU.
        self.warm_window = WindowLimiter(1, settings.llm_warm_min_interval_seconds)


def _state(request: Request) -> State:
    state: State = request.app.state.manas
    return state


def _db_session(request: Request) -> Iterator[Session]:
    yield from _state(request).db.session()


def _visitor(request: Request) -> str:
    """Who is asking, for the per-visitor limits: the IP the trusted proxy reported. Empty (no
    per-visitor limit) without a proxy secret: behind Vercel → Render the socket address may be the same
    proxy for every visitor, and one shared limit would lock everyone out. The global caps still apply."""
    if _state(request).settings.proxy_secret:
        return request.headers.get(CLIENT_IP_HEADER, "").strip() or "proxy"
    return ""


# Module-level so FastAPI can resolve them under `from __future__ import annotations`.
StateDep = Annotated[State, Depends(_state)]
SessionDep = Annotated[Session, Depends(_db_session)]
VisitorDep = Annotated[str, Depends(_visitor)]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> Any:
        app.state.manas = State(settings)
        log.info(
            "content %s loaded; llm provider: %s", app.state.manas.content.version, settings.llm_provider
        )
        yield

    docs = settings.api_docs
    app = FastAPI(
        title="MANAS-AI API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def require_proxy(request: Request, call_next: Any) -> Any:
        # With a proxy secret set, only the web app's proxy may call the API; /api/health stays open for
        # Render's health check and for waking the service before a demo.
        secret = settings.proxy_secret
        if secret and request.url.path.startswith("/api/") and request.url.path != "/api/health":
            given = request.headers.get(PROXY_HEADER, "")
            if not hmac.compare_digest(given.encode(), secret.encode()):
                return JSONResponse({"detail": "forbidden"}, status_code=403)
        return await call_next(request)

    def language(s: State, lang: str) -> str:
        if lang not in s.content.manifest.languages:
            raise HTTPException(422, f"unsupported language '{lang}'")
        return lang

    def get_record(db: Session, assessment_id: str) -> AssessmentRecord:
        rec = db.get(AssessmentRecord, assessment_id)
        if rec is None:
            raise HTTPException(404, "assessment not found")
        return rec

    @app.get("/api/health")
    def health(s: StateDep) -> dict[str, Any]:
        return {
            "status": "ok",
            "content_version": s.content.version,
            "llm_provider": s.settings.llm_provider,
        }

    @app.get("/api/content")
    def content_bundle(s: StateDep, lang: Annotated[str, Query()] = "en") -> dict[str, Any]:
        """Everything the web app needs to render, already in one language."""
        lang = language(s, lang)
        c = s.content
        q = c.questionnaire
        domains = {d.id: d.name[lang] for d in c.dimensions.domains}
        return {
            "content_version": c.version,
            "language": lang,
            "languages": c.manifest.languages,
            "validated": c.manifest.validated,
            "llm_enabled": s.settings.llm_provider != "template",
            "chat_thread_questions": s.settings.chat_thread_questions,
            "notice": c.manifest.notice[lang],
            "ui": c.i18n[lang],
            "questionnaire": {
                "instruction": q.instruction[lang],
                "break_every": q.break_every,
                "adaptive": bool(c.thresholds.adaptive and c.thresholds.adaptive.enabled),
                "scale": [{"value": label.value, "label": getattr(label, lang)} for label in q.scale.labels],
                "items": [
                    {"id": i.id, "domain": i.domain, "domain_name": domains[i.domain], "text": i.text[lang]}
                    for i in q.items
                ],
            },
            "gunas": [{"id": g.id, "name": g.name[lang], "gist": g.gist[lang]} for g in c.dimensions.gunas],
            "facets": {f.id: f.name[lang] for f in c.dimensions.facets},
            "domains": domains,
            "types": {
                t.id: {
                    "guna": t.guna,
                    "name": getattr(t.name, lang),
                    "name_en": t.name.en,
                    "sanskrit": t.name.sa,
                    "iast": t.name.iast,
                    "summary": t.summary[lang],
                    "classical_ref": t.classical_ref,
                }
                for t in c.types.types
            },
            "portrait": {
                "lead": {g: text[lang] for g, text in c.portrait.lead.items()},
                **{name: getattr(c.portrait, name)[lang] for name in PORTRAIT_LINES},
                "strengths": {f: text[lang] for f, text in c.portrait.strengths.items()},
                "growth": {f: text[lang] for f, text in c.portrait.growth.items()},
            },
            "recommendations": {
                "categories": c.i18n[lang].get("plan", {}).get("categories", {}),
                "diets": [{"id": d.id, "label": d.label[lang]} for d in c.recommendations.diets],
                "conditions": [{"id": x.id, "label": x.label[lang]} for x in c.recommendations.conditions],
                "library": {
                    r.id: {
                        "category": r.category,
                        "title": r.title[lang],
                        "text": r.text[lang],
                        "why": r.why[lang],
                        "sources": r.sources,
                    }
                    for r in c.recommendations.library
                },
            },
            "safety": {
                "disclaimer": c.safety.disclaimer[lang],
                "helplines": [
                    {"name": h.name[lang], "number": h.number, "detail": h.detail[lang], "url": h.url}
                    for h in c.safety.helplines
                ],
                "wellbeing_check": c.safety.wellbeing_check[lang],
                "distress_message": c.safety.distress_message[lang],
            },
            "consent_version": CONSENT_VERSION,
        }

    @app.get("/api/passages/{passage_id}")
    def passage(passage_id: str, s: StateDep) -> dict[str, Any]:
        p = s.content.passages_by_id.get(passage_id)
        if p is None:
            raise HTTPException(404, "passage not found")
        return p.model_dump()

    @app.post("/api/questionnaire/next")
    def questionnaire_next(body: NextIn, s: StateDep, who: VisitorDep) -> AdaptiveStep:
        """Which item to ask next (adaptive questionnaire). Stateless: the answers stay on the device until
        the assessment is submitted, and this endpoint does not store them."""
        if who and not s.steps_per_visitor.allow(who):
            raise HTTPException(429, "too many requests; the questionnaire continues in the fixed order")
        return next_step(s.content, body.answers, body.order)

    @app.post("/api/assessments", status_code=201)
    def create_assessment(body: AssessmentIn, s: StateDep, db: SessionDep, who: VisitorDep) -> AssessmentOut:
        if who and not s.new_per_visitor.allow(who):
            raise HTTPException(429, "too many assessments from this device; try again in an hour")
        if not s.new_per_day.allow("all"):
            log.warning("daily assessment limit (%d) reached", s.settings.assessments_per_day)
            raise HTTPException(429, "the service is busy today; try again tomorrow")
        lang = language(s, body.language)
        if not (body.consent.age_confirmed and body.consent.accepted):
            raise HTTPException(400, "consent and 18+ confirmation are required")
        try:
            result = score(s.content, body.answers, body.seconds, min_answered_ratio=answer_floor(s.content))
        except IncompleteAnswers as exc:
            raise HTTPException(422, str(exc)) from exc
        # Store only what the content defines: known item ids, known preference ids, our consent version.
        c = s.content
        items = {i.id for i in c.questionnaire.items}
        answers = {k: v for k, v in body.answers.items() if k in items}
        seconds = {k: v for k, v in (body.seconds or {}).items() if k in items} or None
        diet_ids = {d.id for d in c.recommendations.diets}
        condition_ids = {x.id for x in c.recommendations.conditions}
        prefs = Preferences(
            diets=[d for d in dict.fromkeys(body.preferences.diets) if d in diet_ids],
            conditions=[x for x in dict.fromkeys(body.preferences.conditions) if x in condition_ids],
        )
        plan = recommend(c, result, prefs)
        rec = AssessmentRecord(
            content_version=c.version,
            language=lang,
            answers=answers,
            seconds=seconds,
            result=result.model_dump(),
            preferences=prefs.model_dump(),
            consent={**body.consent.model_dump(), "version": CONSENT_VERSION},
            wellbeing_low=body.wellbeing_low,
        )
        db.add(rec)
        db.commit()
        return AssessmentOut(
            id=rec.id,
            language=lang,
            result=result,
            plan=plan,
            portrait=describe(c, result),
            show_support=bool(body.wellbeing_low),
        )

    @app.get("/api/assessments/{assessment_id}")
    def read_assessment(assessment_id: str, s: StateDep, db: SessionDep) -> AssessmentOut:
        rec = get_record(db, assessment_id)
        result = AssessmentResult.model_validate(rec.result)
        plan = recommend(s.content, result, Preferences.model_validate(rec.preferences))
        return AssessmentOut(
            id=rec.id,
            language=rec.language,
            result=result,
            plan=plan,
            portrait=describe(s.content, result),
            show_support=bool(rec.wellbeing_low),
        )

    @app.delete("/api/assessments/{assessment_id}", status_code=204)
    def delete_assessment(assessment_id: str, s: StateDep, db: SessionDep) -> None:
        db.delete(get_record(db, assessment_id))
        for key in [k for k in s.explanations if k[0] == assessment_id]:
            del s.explanations[key]
        s.chat_counts.pop(assessment_id, None)
        db.commit()

    @app.post("/api/model/warm", status_code=202)
    def warm_model(s: StateDep, background: BackgroundTasks) -> dict[str, str]:
        """Start AyurParam's GPU ahead of a result. Nothing is generated and nothing about the visitor is
        sent. Returns "off" without a warmable model and "recent" if a warm-up was sent in this window."""
        warm = getattr(s.explainer.provider, "warm", None)
        if warm is None:
            return {"status": "off"}
        if not s.warm_window.allow("all"):
            return {"status": "recent"}

        def run() -> None:
            try:
                warm()
            except LLMError as exc:
                log.warning("model warm-up failed: %s", exc)

        background.add_task(run)
        return {"status": "warming"}

    @app.post("/api/assessments/{assessment_id}/explanation")
    def explanation(
        assessment_id: str, body: LanguageIn, s: StateDep, db: SessionDep, who: VisitorDep
    ) -> Answer:
        rec = get_record(db, assessment_id)
        key = (rec.id, language(s, body.language))
        if key in s.explanations:
            s.explanations.move_to_end(key)
            return s.explanations[key]
        blocked = "visitor_limit" if who and not s.model_per_visitor.allow(who) else None
        answer = s.explainer.explain(AssessmentResult.model_validate(rec.result), key[1], blocked)
        if answer.source == "model":
            s.explanations[key] = answer
            while len(s.explanations) > s.settings.explanation_cache_size:
                s.explanations.popitem(last=False)
        return answer

    @app.post("/api/assessments/{assessment_id}/chat")
    def chat(assessment_id: str, body: QuestionIn, s: StateDep, db: SessionDep, who: VisitorDep) -> Answer:
        if len(body.history) >= s.settings.chat_thread_questions:
            raise HTTPException(422, "thread_full")
        rec = get_record(db, assessment_id)
        lang = language(s, body.language)
        asked = s.chat_counts.pop(rec.id, 0) + 1
        s.chat_counts[rec.id] = asked
        while len(s.chat_counts) > s.settings.explanation_cache_size:
            s.chat_counts.popitem(last=False)
        blocked = None
        if asked > s.settings.chat_model_questions_per_assessment:
            blocked = "chat_limit"
        elif who and not s.model_per_visitor.allow(who):
            blocked = "visitor_limit"
        return s.explainer.chat(
            AssessmentResult.model_validate(rec.result),
            body.question,
            lang,
            blocked,
            mode=body.mode,
            history=body.history,
        )

    return app


app = create_app()
