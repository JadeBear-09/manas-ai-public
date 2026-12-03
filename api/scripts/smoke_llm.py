"""Smoke-test a live AyurParam endpoint with the app's real prompts.

    cd api && .venv/bin/python scripts/smoke_llm.py     # reads MANAS_LLM_* from api/.env

For each language, it runs one explanation and two chat questions, and prints the latency, the
answer source (model, or template on fallback), citations, guardrail notes and the start of the
answer. A "template" source with a model_error note usually means the prompt was too long for the
2048-token window or the endpoint timed out.
"""

from __future__ import annotations

import time

from manas_ai.config import get_settings
from manas_ai.content.loader import load_content
from manas_ai.llm.explain import Explainer
from manas_ai.llm.providers import build_provider
from manas_ai.scoring.engine import score
from manas_ai.scoring.identifiability import ideal_answers

QUESTIONS = {
    "en": ["How can I become calmer?", "What does Charaka say about sleep?"],
    # The first Hindi question is the suggestion chip that once made the model loop (2026-11-29).
    "hi": ["मैं सत्त्व कैसे बढ़ाऊँ?", "नींद के बारे में चरक क्या कहते हैं?"],
}


def main() -> None:
    # Show raw model errors in the notes here; the live API keeps them in its log only.
    settings = get_settings().model_copy(update={"expose_model_errors": True})
    if settings.llm_provider == "template":
        raise SystemExit("Set MANAS_LLM_PROVIDER (hf_space or openai) and its settings in api/.env first.")
    content = load_content(settings.content_dir)
    explainer = Explainer(content, settings, build_provider(settings))
    result = score(content, ideal_answers(content, content.types_by_id["yamya"]))

    for lang, questions in QUESTIONS.items():
        calls = [("explain", lambda lang=lang: explainer.explain(result, lang))]
        calls += [(f"chat: {q}", lambda q=q, lang=lang: explainer.chat(result, q, lang)) for q in questions]
        for label, call in calls:
            start = time.perf_counter()
            answer = call()
            took = time.perf_counter() - start
            print(f"[{lang}] {label}\n  {took:5.1f}s  source={answer.source}  citations={answer.citations}")
            if answer.notes:
                print(f"  notes={answer.notes}")
            print("  " + answer.text[:240].replace("\n", " ") + ("…" if len(answer.text) > 240 else ""))


if __name__ == "__main__":
    main()
