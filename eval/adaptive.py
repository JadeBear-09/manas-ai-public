"""Does the adaptive questionnaire give the same result as answering all items, and how many
questions does it ask?

Simulated respondents only: for each of the sixteen types, answers are that type's predicted answers
plus random noise, rounded to the scale. Each respondent is scored on all items (the full
questionnaire) and run through the adaptive one. This checks the stopping rule against the engine's
own full-length result; it says nothing about validity on real people (that needs pilot data, P6).

Run:  api/.venv/bin/python eval/adaptive.py [--per-type 30] [--seed 0] [--out eval/results/adaptive.json]
Content options can be tried without editing files:  --min-items 20 --stable-for 3 --enable
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api" / "src"))

from manas_ai.content.loader import load_content  # noqa: E402
from manas_ai.scoring import adaptive  # noqa: E402
from manas_ai.recommend.engine import recommend  # noqa: E402
from manas_ai.scoring.engine import score  # noqa: E402
from manas_ai.scoring.portrait import describe  # noqa: E402

NOISE_LEVELS = {"low": 0.12, "medium": 0.22, "high": 0.32}


def simulate(c, preds, type_id, sd, rng):
    scale = c.questionnaire.scale
    out = {}
    for item_id, x in preds[type_id].items():
        noisy = min(1.0, max(0.0, x + rng.gauss(0, sd)))
        out[item_id] = round(scale.min + noisy * (scale.max - scale.min))
    return out


def headline(result):
    cls = result.classification
    return cls.types[0] if cls.types else "unclear"


def run_adaptive(c, truth):
    answers, order = {}, []
    while True:
        step = adaptive.next_step(c, answers, order)
        if step.done:
            return answers, step
        answers[step.next_item] = truth[step.next_item]
        order.append(step.next_item)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-type", type=int, default=30)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument(
        "--out", type=Path, default=ROOT / "eval" / "results" / "adaptive.json"
    )
    ap.add_argument("--min-items", type=int)
    ap.add_argument("--stable-for", type=int)
    ap.add_argument("--answer-sd", type=float)
    ap.add_argument(
        "--enable",
        action="store_true",
        help="evaluate with adaptive on even if content has it off",
    )
    args = ap.parse_args()

    c = load_content(ROOT / "content")
    rules = c.thresholds.adaptive
    assert rules is not None, "content/scoring/thresholds.yaml has no adaptive block"
    overrides = {"enabled": True if args.enable else rules.enabled}
    if args.min_items:
        overrides["min_items"] = args.min_items
    if args.stable_for:
        overrides["stable_for"] = args.stable_for
    if args.answer_sd:
        overrides["answer_sd"] = args.answer_sd
    rules = rules.model_copy(update=overrides)
    c = dataclasses.replace(
        c, thresholds=c.thresholds.model_copy(update={"adaptive": rules})
    )
    if not rules.enabled:
        sys.exit("adaptive is disabled in content; pass --enable to evaluate it anyway")

    preds = adaptive._predictions(c)
    rng = random.Random(args.seed)
    total_items = len(c.questionnaire.items)
    report = {
        "content_version": c.version,
        "rules": rules.model_dump(),
        "per_type": args.per_type,
        "seed": args.seed,
        "items_total": total_items,
        "noise": {},
    }
    for label, sd in NOISE_LEVELS.items():
        rows = []
        for t in c.types.types:
            for _ in range(args.per_type):
                truth = simulate(c, preds, t.id, sd, rng)
                full = score(c, truth)
                asked, step = run_adaptive(c, truth)
                short = score(c, asked, min_answered_ratio=0.0)
                # What else the person sees: the "about you" lines and the plan, both built from facets.
                p_full, p_short = describe(c, full), describe(c, short)
                plan_full, plan_short = recommend(c, full), recommend(c, short)
                rows.append(
                    {
                        "true": t.id,
                        "full": headline(full),
                        "full_kind": full.classification.kind,
                        "adaptive": headline(short),
                        "adaptive_kind": short.classification.kind,
                        "asked": len(asked),
                        "guna_gap": max(
                            abs(a.percent - b.percent)
                            for a, b in zip(full.gunas, short.gunas, strict=True)
                        ),
                        "reason": step.reason,
                        "missing_facets": len(full.facets) - len(short.facets),
                        "same_portrait": p_full == p_short,
                        "same_plan": {x.id for x in plan_full.selected}
                        == {x.id for x in plan_short.selected},
                        "plan_overlap": len(
                            {x.id for x in plan_full.selected}
                            & {x.id for x in plan_short.selected}
                        )
                        / max(1, len(plan_full.selected)),
                    }
                )
        n = len(rows)
        asked = [r["asked"] for r in rows]
        named = [r for r in rows if r["adaptive"] != "unclear"]
        report["noise"][label] = {
            "answer_sd": sd,
            "respondents": n,
            "same_headline_as_full": round(
                sum(r["adaptive"] == r["full"] for r in rows) / n, 3
            ),
            "same_headline_when_full_names_a_type": round(
                sum(r["adaptive"] == r["full"] for r in rows if r["full"] != "unclear")
                / max(1, sum(r["full"] != "unclear" for r in rows)),
                3,
            ),
            "same_kind_as_full": round(
                sum(r["adaptive_kind"] == r["full_kind"] for r in rows) / n, 3
            ),
            "full_recovers_true_type": round(
                sum(r["full"] == r["true"] for r in rows) / n, 3
            ),
            "adaptive_recovers_true_type": round(
                sum(r["adaptive"] == r["true"] for r in rows) / n, 3
            ),
            "adaptive_named_type_is_true": round(
                sum(r["adaptive"] == r["true"] for r in named) / len(named), 3
            )
            if named
            else None,
            "guna_percent_gap_mean": round(
                statistics.mean(r["guna_gap"] for r in rows), 1
            ),
            "guna_percent_gap_p90": sorted(r["guna_gap"] for r in rows)[int(0.9 * n)],
            "same_about_you_lines_as_full": round(
                sum(r["same_portrait"] for r in rows) / n, 3
            ),
            "same_plan_as_full": round(sum(r["same_plan"] for r in rows) / n, 3),
            "plan_overlap_mean": round(
                statistics.mean(r["plan_overlap"] for r in rows), 3
            ),
            "respondents_with_an_unmeasured_facet": round(
                sum(r["missing_facets"] > 0 for r in rows) / n, 3
            ),
            "stopped_early": round(sum(r["asked"] < total_items for r in rows) / n, 3),
            "questions_mean": round(statistics.mean(asked), 1),
            "questions_median": statistics.median(asked),
            "questions_min": min(asked),
        }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["noise"], indent=2))


if __name__ == "__main__":
    main()
