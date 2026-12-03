"""Language-model providers behind one small interface.

* ``hf_space``: an AyurParam Gradio Space (ZeroGPU), via ``gradio_client``.
* ``openai``: any OpenAI-compatible ``/chat/completions`` endpoint. That covers the Modal server in
  ``deploy/modal`` as well as llama.cpp, Ollama and vLLM for local work.
* ``template`` (no provider): the API answers from content templates only.
"""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from ..config import Settings

# /warm only queues a container start, so it answers quickly.
WARM_TIMEOUT_SECONDS = 15.0


class LLMError(RuntimeError):
    pass


class LLMProvider(Protocol):
    name: str

    def generate(self, system: str, user: str) -> str: ...


class OpenAICompatProvider:
    name = "openai"

    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self.settings = settings
        headers = {"Authorization": f"Bearer {settings.llm_api_key}"} if settings.llm_api_key else {}
        self.client = client or httpx.Client(
            base_url=settings.llm_base_url.rstrip("/"),
            headers=headers,
            timeout=settings.llm_timeout_seconds,
            follow_redirects=True,  # Modal answers 303 and a poll URL when a request runs past 150 s
        )

    def generate(self, system: str, user: str) -> str:
        payload = {
            "model": self.settings.llm_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": self.settings.llm_max_tokens,
            "temperature": self.settings.llm_temperature,
        }
        try:
            resp = self.client.post("/chat/completions", json=payload)
            resp.raise_for_status()
            return str(resp.json()["choices"][0]["message"]["content"]).strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"LLM request failed: {exc}") from exc

    def warm(self) -> None:
        """Ask the server to start a GPU container without generating anything. Only the Modal server
        in ``deploy/modal`` has ``/warm``; other OpenAI-compatible servers answer 404, which is harmless."""
        try:
            self.client.post("/warm", timeout=WARM_TIMEOUT_SECONDS).raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMError(f"warm request failed: {exc}") from exc


class HFSpaceProvider:
    """Calls the ``/generate`` endpoint of a Gradio Space. The Hugging Face token (MANAS_LLM_API_KEY)
    decides whose ZeroGPU quota is used; without one, calls get the small anonymous quota."""

    name = "hf_space"

    def __init__(self, settings: Settings) -> None:
        if not settings.llm_space_id:
            raise ValueError("MANAS_LLM_SPACE_ID is required for the hf_space provider")
        self.settings = settings
        self._client: Any = None

    def _connect(self) -> Any:
        if self._client is None:
            from gradio_client import Client  # optional dependency: pip install ".[space]"

            self._client = Client(
                self.settings.llm_space_id, token=self.settings.llm_api_key or None, verbose=False
            )
        return self._client

    def generate(self, system: str, user: str) -> str:
        try:
            job = self._connect().submit(
                system,
                user,
                self.settings.llm_max_tokens,
                self.settings.llm_temperature,
                api_name="/generate",
            )
            return str(job.result(timeout=self.settings.llm_timeout_seconds)).strip()
        except Exception as exc:  # gradio_client raises many types (AppError, TimeoutError, httpx errors)
            self._client = None if "connect" in str(exc).lower() else self._client
            raise LLMError(f"Space request failed: {exc}") from exc


def build_provider(settings: Settings) -> LLMProvider | None:
    if settings.llm_provider == "openai":
        return OpenAICompatProvider(settings)
    if settings.llm_provider == "hf_space":
        return HFSpaceProvider(settings)
    return None
