"""``manas-content``: validate the content directory and report how far it is reviewed.

Exit status is non-zero when any rule fails, so CI and ``make check`` stop on bad content.
"""

from __future__ import annotations

import argparse
import sys

from ..config import get_settings
from ..scoring.identifiability import identifiability_report
from .loader import ContentError, load_content
from .validate import validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="manas-content", description=__doc__)
    parser.add_argument("--content-dir", default=None, help="defaults to MANAS_CONTENT_DIR")
    args = parser.parse_args(argv)

    root = args.content_dir or get_settings().content_dir
    try:
        content = load_content(root)
    except ContentError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1

    problems = validate(content)
    report = identifiability_report(content)
    problems.extend(report.problems)

    print(f"content {content.version} from {content.root}")
    print(
        f"  {len(content.questionnaire.items)} items · {len(content.types.types)} types · "
        f"{len(content.corpus)} passages · {len(content.recommendations.library)} recommendations"
    )
    drafts = [
        name
        for name, status in [
            ("questionnaire", content.questionnaire.status),
            ("weights", content.weights.status),
            ("types", content.types.status),
            ("thresholds", content.thresholds.status),
            ("portrait", content.portrait.status),
            ("recommendations", content.recommendations.status),
        ]
        if status == "draft"
    ]
    unverified = sum(1 for p in content.corpus if p.verification_status != "verified")
    if drafts:
        print(f"  draft (needs expert review): {', '.join(drafts)}")
    if unverified:
        print(f"  corpus passages not yet verified by an expert: {unverified}/{len(content.corpus)}")
    print(f"  identifiability: {report.recovered}/{report.total} types recovered from their own profile")

    if problems:
        print(f"\n✗ {len(problems)} problem(s):", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print("✓ content is valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
