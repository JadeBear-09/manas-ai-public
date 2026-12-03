"""Build the expert-review spreadsheet from content/.

    cd api && .venv/bin/python scripts/export_review.py [output.xlsx]

One sheet per thing to review: verses, the 16 types, questions, practices and safety text. Every
row has a "Verdict" dropdown and a "Correction / comment" cell for the reviewer. Each row's ID
matches the content file, so corrections can be applied there.
The file is generated: regenerate it after content changes rather than editing it by hand.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from manas_ai.config import get_settings
from manas_ai.content.loader import ContentBundle, load_content
from manas_ai.content.schemas import Passage

FONT = "Arial"
HEADER_FILL = PatternFill("solid", fgColor="4F7360")
INPUT_FILL = PatternFill("solid", fgColor="FFF4CC")  # the cells the reviewer fills in
EXAMPLE_FILL = PatternFill("solid", fgColor="EDEDED")
THIN = Border(bottom=Side(style="thin", color="DDDDDD"))
VERDICTS = ["OK", "Change", "Remove", "Unsure"]
DEFAULT_OUT = Path(__file__).resolve().parents[2] / "docs" / "review" / "MANAS-AI_expert_review.xlsx"


def _strength(w: float) -> str:
    size = "strongly" if abs(w) >= 0.8 else "somewhat" if abs(w) >= 0.5 else "slightly"
    return size if w > 0 else f"{size}, reversed"


VERSE_ORDER = ["CS-SHA", "CS-SU", "CS-VI", "CS-CHI", "AH", "BG", "YS"]


def _verse_order(p: Passage) -> tuple[int, str]:
    """Charaka's satva chapter first (what the result rests on), then the rest of Charaka, then allied texts."""
    prefix = next((i for i, pre in enumerate(VERSE_ORDER) if p.id.startswith(pre + "-")), len(VERSE_ORDER))
    nums = [int(x) if x.isdigit() else 0 for x in p.id.split("-")[-1].split(".")]
    return prefix, ".".join(f"{n:04d}" for n in nums)


def _sheet(wb: Workbook, title: str, headers: list[tuple[str, int]], rows: list[list[object]]) -> Worksheet:
    ws = wb.create_sheet(title)
    for col, (name, width) in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.font = Font(name=FONT, bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.row_dimensions[1].height = 30
    for r, values in enumerate(rows, start=2):
        for c, value in enumerate(values, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.font = Font(name=FONT, size=10)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = THIN

    # The last two columns are the reviewer's: Verdict (dropdown) and Correction / comment.
    n = len(headers)
    verdict_col, comment_col = get_column_letter(n - 1), get_column_letter(n)
    last = len(rows) + 1
    dv = DataValidation(type="list", formula1=f'"{",".join(VERDICTS)}"', allow_blank=True)
    dv.add(f"{verdict_col}2:{verdict_col}{last}")
    ws.add_data_validation(dv)
    for r in range(2, last + 1):
        ws[f"{verdict_col}{r}"].fill = INPUT_FILL
        ws[f"{comment_col}{r}"].fill = INPUT_FILL
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:{comment_col}{last}"
    return ws


def build(c: ContentBundle) -> Workbook:
    wb = Workbook()
    start = wb.active
    assert start is not None
    start.title = "Start here"
    facet_name = {f.id: f.name["en"] for f in c.dimensions.facets}
    guna_name = {g.id: g.name["en"] for g in c.dimensions.gunas}

    # ── Start here ──
    lines: list[tuple[str, str]] = [
        ("MANAS-AI · Expert review", "title"),
        (f"Content version {c.version} · generated {date.today().isoformat()}", "muted"),
        ("", ""),
        ("What to do", "h"),
        ("On each sheet, read a row and fill in only the two yellow columns on the right:", ""),
        ("  Verdict: choose OK, Change, Remove or Unsure from the dropdown.", ""),
        ("  Correction / comment: write the corrected text, or why it is wrong.", ""),
        ("Leave the other columns as they are. They are generated from the app's content files.", ""),
        ("", ""),
        ("Order of priority (most important first)", "h"),
        (
            "1 Verses: is the Sanskrit right for the Trikamji edition, and are the English and Hindi meanings faithful?",
            "",
        ),
        ("2 Types: do the traits and plain-language summaries fairly reflect Charaka Sharira 4.37–39?", ""),
        ("3 Questions: is each statement clear and neutral, and does it measure the tendency it says?", ""),
        ("4 Practices: is each one safe, general (not treatment), and correctly linked to its verse?", ""),
        ("5 Safety: are the disclaimer, helplines and messages appropriate?", ""),
        ("", ""),
        ("Rules of thumb", "h"),
        (
            "Questions are modern operational interpretations, not quotations. They must not screen for illness.",
            "",
        ),
        ("Rajasa and Tamasa descriptions should read as tendencies to work with, never as judgements.", ""),
        ("The app shows every verse with 'Awaiting expert verification' until you mark it OK.", ""),
        ("", ""),
        ("Example of a filled-in row (from sheet 1)", "h"),
    ]
    for r, (text, style) in enumerate(lines, start=1):
        cell = start.cell(row=r, column=1, value=text)
        size, bold, color = {
            "title": (16, True, "1F2A2E"),
            "h": (11, True, "4F7360"),
            "muted": (9, False, "777777"),
        }.get(style, (10, False, "1F2A2E"))
        cell.font = Font(name=FONT, size=size, bold=bold, color=color)
    ex_row = len(lines) + 1
    example = [
        ("ID", "CS-SHA-4.37.3"),
        (
            "English meaning (draft)",
            "Possessing authority, whose words are accepted, … know such a person as Aindra.",
        ),
        ("Verdict", "Change"),
        ("Correction / comment", "'ādeyavākyaṃ' is better rendered as 'whose words are respected'."),
    ]
    for i, (label, value) in enumerate(example):
        start.cell(row=ex_row + i, column=1, value=label).font = Font(name=FONT, size=10, bold=True)
        cell = start.cell(row=ex_row + i, column=2, value=value)
        cell.font = Font(name=FONT, size=10, italic=True)
        cell.fill = EXAMPLE_FILL
    start.column_dimensions["A"].width = 30
    start.column_dimensions["B"].width = 90

    # ── 1 Verses ──
    _sheet(
        wb,
        "1 Verses",
        [
            ("ID", 16),
            ("Text and reference", 22),
            ("Sanskrit", 45),
            ("Transliteration (IAST)", 45),
            ("English meaning (draft)", 50),
            ("Hindi meaning (draft)", 50),
            ("Licence / source", 22),
            ("Verdict", 11),
            ("Correction / comment", 40),
        ],
        [
            [
                p.id,
                f"{p.text_name}, {p.section} {p.chapter}.{p.verse}",
                p.sanskrit,
                p.transliteration,
                p.translation["en"],
                p.translation["hi"],
                f"{p.license}\n{p.edition}",
                None,
                None,
            ]
            for p in sorted(c.corpus, key=_verse_order)
        ],
    )

    # ── 2 Types ──
    _sheet(
        wb,
        "2 Types",
        [
            ("ID", 12),
            ("Guna", 9),
            ("Name", 16),
            ("Verse", 15),
            ("Traits we read in the verse", 40),
            ("Summary shown to users (English)", 45),
            ("Summary (Hindi)", 45),
            ("Expected tendencies used for matching (0 = absent, 1 = strong)", 40),
            ("Verdict", 11),
            ("Correction / comment", 40),
        ],
        [
            [
                t.id,
                guna_name[t.guna],
                f"{t.name.sa} · {t.name.iast}",
                t.classical_ref,
                "; ".join(t.traits),
                t.summary["en"],
                t.summary["hi"],
                "\n".join(
                    f"{facet_name[f]}: {v:.2f}" for f, v in sorted(t.profile.items(), key=lambda kv: -kv[1])
                ),
                None,
                None,
            ]
            for t in c.types.types
        ],
    )

    # ── 3 Questions ──
    domain_name = {d.id: d.name["en"] for d in c.dimensions.domains}
    _sheet(
        wb,
        "3 Questions",
        [
            ("ID", 12),
            ("Domain", 14),
            ("Statement (English)", 50),
            ("Statement (Hindi)", 50),
            ("Agreeing points towards (Guna)", 28),
            ("Tendencies it measures", 30),
            ("Verdict", 11),
            ("Correction / comment", 40),
        ],
        [
            [
                i.id,
                domain_name[i.domain],
                i.text["en"],
                i.text["hi"],
                "\n".join(f"{guna_name[g]} ({_strength(w)})" for g, w in c.weights.items[i.id].guna.items()),
                "\n".join(
                    f"{facet_name[f]} ({_strength(w)})" for f, w in c.weights.items[i.id].facet.items()
                ),
                None,
                None,
            ]
            for i in c.questionnaire.items
        ],
    )

    # ── 4 Practices ──
    conditions = {x.id: x.label["en"] for x in c.recommendations.conditions}
    _sheet(
        wb,
        "4 Practices",
        [
            ("ID", 14),
            ("Category", 10),
            ("Title", 22),
            ("Practice (English)", 45),
            ("Why (English)", 40),
            ("Verse(s)", 16),
            ("Not shown to people with", 24),
            ("Practice (Hindi)", 45),
            ("Verdict", 11),
            ("Correction / comment", 40),
        ],
        [
            [
                r.id,
                r.category,
                r.title["en"],
                r.text["en"],
                r.why["en"],
                "\n".join(r.sources),
                "\n".join(conditions[x] for x in r.contraindications) or "-",
                r.text["hi"],
                None,
                None,
            ]
            for r in c.recommendations.library
        ],
    )

    # ── 5 Safety ──
    s = c.safety
    safety_rows: list[list[object]] = [
        ["Disclaimer", s.disclaimer["en"], s.disclaimer["hi"], None, None],
        ["Wellbeing check-in question", s.wellbeing_check["en"], s.wellbeing_check["hi"], None, None],
        [
            "Message shown when someone seems in distress",
            s.distress_message["en"],
            s.distress_message["hi"],
            None,
            None,
        ],
        [
            "Reply to medicine / diagnosis questions",
            s.refusal_message["en"],
            s.refusal_message["hi"],
            None,
            None,
        ],
        *[
            [f"Helpline: {h.name['en']}", f"{h.number}: {h.detail['en']}", h.detail["hi"], None, None]
            for h in s.helplines
        ],
        [
            "Words that trigger the distress message",
            ", ".join(s.distress_terms.get("en", [])),
            ", ".join(s.distress_terms.get("hi", [])),
            None,
            None,
        ],
    ]
    _sheet(
        wb,
        "5 Safety",
        [("Item", 30), ("English", 60), ("Hindi", 60), ("Verdict", 11), ("Correction / comment", 40)],
        safety_rows,
    )
    return wb


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    build(load_content(get_settings().content_dir)).save(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
