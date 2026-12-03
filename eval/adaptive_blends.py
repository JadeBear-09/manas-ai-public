"""How often does the adaptive questionnaire turn a blend into a single type?

Simulated respondents only, scored by the rule engine. "Pure" respondents answer like one type plus
noise (as in eval/adaptive.py); "two-type mix" respondents answer halfway between two random types plus
noise. For each, the full questionnaire's classification is compared with the adaptive one, run with
adaptive switched on whatever content says. Optional extra margins show stricter stopping rules
(stop only when the engine's margin is at least clear_min_margin + extra).

Run:  api/.venv/bin/python eval/adaptive_blends.py [--n 500] [--sd 0.17] [--out eval/results/adaptive_blends.json]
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
sys.path.insert(0, str(ROOT / "eval"))

from adaptive import run_adaptive, simulate  # noqa: E402

from manas_ai.content.loader import load_content  # noqa: E402
from manas_ai.scoring import adaptive  # noqa: E402
from manas_ai.scoring.engine import score  # noqa: E402


def mix(c, preds, a, b, sd, rng):
    scale = c.questionnaire.scale
    out = {}
    for item_id in preds[a]:
        x = min(1.0, max(0.0, (preds[a][item_id] + preds[b][item_id]) / 2 + rng.gauss(0, sd)))
        out[item_id] = round(scale.min + x * (scale.max - scale.min))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--sd", type=float, default=0.17)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--extra", type=float, nargs="*", default=[0.0, 0.02, 0.04])
    ap.add_argument("--out", type=Path, default=ROOT / "eval" / "results" / "adaptive_blends.json")
    args = ap.parse_args()

    c = load_content(ROOT / "content")
    on = c.thresholds.adaptive.model_copy(update={"enabled": True})
    c = dataclasses.replace(c, thresholds=c.thresholds.model_copy(update={"adaptive": on}))
    preds = adaptive._predictions(c)
    types = [t.id for t in c.types.types]
    base_margin = c.thresholds.type_match.clear_min_margin
    original = adaptive._settled

    report = {"content_version": c.version, "rules": on.model_dump(), "n": args.n, "sd": args.sd,
              "seed": args.seed, "items_total": len(c.questionnaire.items), "variants": {}}
    for extra in args.extra:
        def settled(c_, clean, order, post, stable_for, extra=extra):
            if not original(c_, clean, order, post, stable_for):
                return False
            return score(c_, clean, min_answered_ratio=0.0).classification.margin >= base_margin + extra

        adaptive._settled = settled
        variant = {}
        for kind in ("pure", "two_type_mix"):
            rng = random.Random(args.seed)
            blends = lost = same = 0
            asked_counts = []
            for _ in range(args.n):
                if kind == "pure":
                    truth = simulate(c, preds, rng.choice(types), args.sd, rng)
                else:
                    truth = mix(c, preds, *rng.sample(types, 2), args.sd, rng)
                full = score(c, truth)
                asked, _ = run_adaptive(c, truth)
                short = score(c, asked, min_answered_ratio=0.0)
                asked_counts.append(len(asked))
                same += full.classification.types == short.classification.types
                if full.classification.kind == "mixed":
                    blends += 1
                    lost += short.classification.kind != "mixed"
            variant[kind] = {
                "blends_on_full": blends,
                "blends_lost_by_adaptive": lost,
                "share_of_blends_lost": round(lost / blends, 3) if blends else None,
                "same_types_as_full": round(same / args.n, 3),
                "questions_mean": round(statistics.mean(asked_counts), 1),
                "questions_median": statistics.median(asked_counts),
            }
        report["variants"][f"margin_plus_{extra:.2f}"] = variant
    adaptive._settled = original

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report["variants"], indent=1))


if __name__ == "__main__":
    main()
