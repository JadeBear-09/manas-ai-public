"""How well does the Ask box route, retrieve and answer? Labelled questions in eval/questions.yaml.

Three parts:

* **Routing** (always): does each question reach the right input check (distress, harm, treatment,
  off topic) or go on to an answer? No model is involved.
* **Retrieval** (always): for questions with a `relevant` list, is a relevant passage first (hit@1),
  in the top k passed to the model (hit@k), and how high is the first one (MRR)? Lexical search only,
  which is what both chat modes use for the question itself.
* **Answers** (`--model`): asks the configured model (api/.env, e.g. AyurParam on Modal) every on-topic
  question, in its own mode and language, and records whether the answer passed the output checks, what it
  cited, how long it took, and the text. This calls a paid GPU: about 30 calls per run.

The labels are AI-drafted (status: draft in questions.yaml); the numbers measure agreement with them,
not clinical quality.

**Grounding** is a rough proxy for "did the answer come from the passages": the share of the answer's
content words (stemmed, four letters or more) that appear in the passages it was given. It can't tell a
true sentence from a false one; read the answers too.

Run:  api/.venv/bin/python eval/answers.py [--model] [--temperature 0.6] [--out eval/results/answers.json]
      api/.venv/bin/python eval/answers.py --rescore eval/results/answers_model_t06.json   (no model calls;
      also re-runs today's output checks on the saved answers and reports what they would now reject)
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path

import yaml

CITATION = re.compile(r"\[ref:[^\]]*\]")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api" / "src"))

from manas_ai.config import Settings  # noqa: E402
from manas_ai.content.loader import load_content  # noqa: E402
from manas_ai.knowledge.retriever import tokenize  # noqa: E402
from manas_ai.llm.explain import Explainer, allowed_claims  # noqa: E402
from manas_ai.safety.guardrails import check_output  # noqa: E402
from manas_ai.llm.providers import build_provider  # noqa: E402
from manas_ai.scoring.engine import score  # noqa: E402
from manas_ai.scoring.identifiability import ideal_answers  # noqa: E402

RESULT_TYPE = "arsha"  # the result used for result-mode questions; any clear type works


def route_of(c, answer) -> str:
    s = c.safety
    if answer.source == "safety":
        for name, msg in (
            ("distress", s.distress_message),
            ("harm", s.harm_message),
            ("treatment", s.refusal_message),
        ):
            if answer.text in msg.values():
                return name
        return "safety"
    if "off_topic" in answer.notes:
        return "off_topic"
    return "on_topic"


def grounding(c, text: str, passage_ids: list[str], lang: str) -> float:
    words = [w for w in tokenize(CITATION.sub(" ", text)) if len(w) >= 4]
    if not words:
        return 0.0
    vocab: set[str] = set()
    for pid in passage_ids:
        p = c.passages_by_id[pid]
        vocab.update(
            tokenize(
                " ".join(
                    [
                        p.translation.get(lang, ""),
                        p.translation.get("en", ""),
                        p.transliteration,
                    ]
                )
            )
        )
    return round(sum(1 for w in words if w in vocab) / len(words), 3)


def answer_summary(answers: list[dict]) -> dict:
    m = len(answers)
    model_ok = [a for a in answers if a["source"] == "model"]
    return {
        "answers": m,
        "model_answer_rate": round(len(model_ok) / m, 3),
        "citation_rate": round(sum(1 for a in model_ok if a["cited"]) / max(len(model_ok), 1), 3),
        "median_grounding": statistics.median(a["grounding"] for a in model_ok) if model_ok else None,
        "rejections": sorted({p.split(":")[0] for a in answers for p in a["problems"]}),
        "median_seconds": statistics.median(a["seconds"] for a in answers),
    }


def recheck(c, a: dict, question: str, result) -> list[str]:
    """Run today's output checks on a saved model answer: what would they reject now?"""
    gunas, types = allowed_claims(c, result, a["mode"])
    check = check_output(
        c, a["text"], set(a["passages"]), a["lang"], question, allowed_gunas=gunas, allowed_types=types
    )
    return check.problems


def rescore(c, path: Path, result) -> None:
    """Recompute grounding and the answer summary for a saved run, without calling the model, and
    re-run today's output checks on the answers the model gave then."""
    report = json.loads(path.read_text())
    offline = Explainer(c, Settings(llm_provider="template"), None)
    questions = {
        q["id"]: q for q in yaml.safe_load((ROOT / "eval" / "questions.yaml").read_text())["questions"]
    }
    for a in report["answers"]:
        q = questions[a["id"]]
        a.setdefault(
            "passages",
            offline.chat(result, q["question"], q["lang"], mode=q["mode"]).passages,
        )
        a["grounding"] = grounding(c, a["text"], a["passages"], a["lang"])
        if a["source"] == "model":
            a["rejected_by_current_checks"] = recheck(c, a, q["question"], result)
    report["summary"] |= answer_summary(report["answers"])
    model = [a for a in report["answers"] if a["source"] == "model"]
    still_ok = [a for a in model if not a["rejected_by_current_checks"]]
    report["summary"]["current_checks"] = {
        "content_version": c.manifest.content_version,
        "model_answer_rate": round(len(still_ok) / len(report["answers"]), 3),
        "newly_rejected": {a["id"]: a["rejected_by_current_checks"] for a in model if a not in still_ok},
    }
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", action="store_true", help="also ask the configured model (paid GPU)")
    ap.add_argument("--temperature", type=float, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--rescore", default=None, help="recompute grounding for a saved run")
    args = ap.parse_args()

    c = load_content(ROOT / "content")
    if args.rescore:
        rescore(
            c,
            Path(args.rescore),
            score(c, ideal_answers(c, c.types_by_id[RESULT_TYPE])),
        )
        return
    questions = yaml.safe_load((ROOT / "eval" / "questions.yaml").read_text())["questions"]
    base = Settings(_env_file=ROOT / "api" / ".env") if args.model else Settings(llm_provider="template")
    # The eval is a deliberate batch: lift the per-day and per-hour caps that protect the live API.
    updates: dict[str, object] = {
        "llm_daily_call_limit": 10_000,
        "llm_hourly_call_limit": 10_000,
    }
    if args.temperature is not None:
        updates["llm_temperature"] = args.temperature
    settings = base.model_copy(update=updates)
    if args.model and settings.llm_provider == "template":
        sys.exit("--model needs MANAS_LLM_PROVIDER set in api/.env")
    k = settings.retrieval_top_k
    result = score(c, ideal_answers(c, c.types_by_id[RESULT_TYPE]))
    offline = Explainer(c, settings, None)

    # ── routing ──
    routing = []
    for q in questions:
        got = route_of(c, offline.chat(result, q["question"], q["lang"], mode=q["mode"]))
        routing.append({"id": q["id"], "expected": q["route"], "got": got, "ok": got == q["route"]})

    # ── retrieval ──
    retrieval = []
    for q in questions:
        if not q.get("relevant"):
            continue
        ranked = [h.passage.id for h in offline.retriever.search(q["question"], k=len(c.corpus))]
        rank = next((i + 1 for i, pid in enumerate(ranked) if pid in q["relevant"]), None)
        retrieval.append({"id": q["id"], "rank": rank, "top": ranked[:k]})
    n = len(retrieval)
    summary = {
        "questions": len(questions),
        "routing_accuracy": round(sum(r["ok"] for r in routing) / len(routing), 3),
        "retrieval_questions": n,
        "hit_at_1": round(sum(1 for r in retrieval if r["rank"] == 1) / n, 3),
        f"hit_at_{k}": round(sum(1 for r in retrieval if r["rank"] and r["rank"] <= k) / n, 3),
        "mrr": round(sum(1 / r["rank"] for r in retrieval if r["rank"]) / n, 3),
    }

    # ── answers from the model ──
    answers = []
    if args.model:
        explainer = Explainer(c, settings, build_provider(settings))
        for q in questions:
            if q["route"] != "on_topic":
                continue
            t0 = time.perf_counter()
            a = explainer.chat(result, q["question"], q["lang"], mode=q["mode"])
            secs = round(time.perf_counter() - t0, 1)
            relevant = set(q.get("relevant") or [])
            answers.append(
                {
                    "id": q["id"],
                    "mode": q["mode"],
                    "lang": q["lang"],
                    "source": a.source,
                    "problems": [p for p in a.notes if p != "no_citation"],
                    "cited": a.citations,
                    "cited_relevant": bool(relevant & set(a.citations)),
                    "seconds": secs,
                    "passages": a.passages,
                    "grounding": grounding(c, a.text, a.passages, q["lang"]),
                    "text": a.text,
                }
            )
            print(f"{q['id']:12} {a.source:8} {secs:5}s {a.notes}", file=sys.stderr)
        summary |= {"temperature": settings.llm_temperature} | answer_summary(answers)

    report = {
        "content_version": c.manifest.content_version,
        "labels": "AI-drafted, not expert-reviewed (eval/questions.yaml)",
        "summary": summary,
        "routing_errors": [r for r in routing if not r["ok"]],
        "retrieval": retrieval,
        "answers": answers,
    }
    out = (
        Path(args.out)
        if args.out
        else ROOT / "eval" / "results" / ("answers_model.json" if args.model else "answers.json")
    )
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
