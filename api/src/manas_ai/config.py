"""Runtime settings, read from environment variables (prefix ``MANAS_``) or a ``.env`` file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MANAS_", env_file=".env", extra="ignore")

    content_dir: Path = _REPO_ROOT / "content"
    database_url: str = "sqlite:///./manas.db"
    cors_origins: list[str] = ["http://localhost:3000"]

    # LLM: "template" needs no model; "hf_space" calls an AyurParam Gradio Space;
    # "openai" talks to any OpenAI-compatible /v1/chat/completions endpoint (deploy/modal, llama.cpp,
    # Ollama, vLLM). For hf_space, llm_api_key is a Hugging Face token.
    llm_provider: Literal["template", "hf_space", "openai"] = "template"
    llm_space_id: str = ""
    llm_base_url: str = "http://localhost:8001/v1"
    llm_api_key: str = ""
    llm_model: str = "bharatgenai/AyurParam"
    llm_timeout_seconds: float = 150.0
    llm_max_tokens: int = 300
    llm_temperature: float = 0.6

    retrieval_top_k: int = 4

    # Abuse and cost limits. Every model call can start a paid GPU, so the API stops calling the model
    # after this many calls per UTC day and answers from the passage template instead.
    llm_daily_call_limit: int = 400
    # No more than this many in any one clock hour, so one script cannot spend the whole day in minutes.
    llm_hourly_call_limit: int = 80
    # The web app asks the API to start the model's GPU shortly before a result is shown, so the
    # explanation comes from AyurParam instead of the template after a cold start. At most one such
    # request reaches the model per this many seconds, so it cannot be used to keep the GPU running.
    llm_warm_min_interval_seconds: int = 60
    # Chat questions answered by the model per assessment; later ones get the passage template.
    chat_model_questions_per_assessment: int = 25
    # Questions in one Ask thread. Earlier turns of the thread are sent with each follow-up so AyurParam
    # keeps the topic; after this many the person starts a new chat. The web reads it from
    # /api/content.
    chat_thread_questions: int = 5
    # Show the model's raw error text in answer notes. Off in production: it can contain the model URL.
    expose_model_errors: bool = False
    explanation_cache_size: int = 2000
    # Per-visitor limits (per clock hour) and a global cap on new assessments per UTC day, which keeps
    # the free database from being filled by a script (one assessment is about 3.5 KB).
    assessments_per_visitor_per_hour: int = 10
    model_calls_per_visitor_per_hour: int = 30
    # Adaptive "next question" lookups per visitor per hour (about 20–44 per questionnaire). Over the
    # limit, the web app falls back to the fixed order.
    adaptive_steps_per_visitor_per_hour: int = 600
    assessments_per_day: int = 2000
    # The same value as API_PROXY_SECRET on Vercel. When set, the API serves only requests that came
    # through the web app's proxy, and takes the visitor's IP from the header that proxy adds. Without it,
    # the IP comes from X-Forwarded-For, which a caller can fake by calling the API directly.
    proxy_secret: str = ""
    # Interactive API docs at /docs. Off unless asked for (`make dev-api` turns them on), so a deployment
    # that forgets the setting does not publish them.
    api_docs: bool = False

    @field_validator("database_url")
    @classmethod
    def _use_psycopg3(cls, url: str) -> str:
        """Hosted Postgres (Neon, Render, Supabase) hands out ``postgres://`` or ``postgresql://`` URLs.
        SQLAlchemy reads those as psycopg2, which is not installed, so point them at psycopg 3."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
