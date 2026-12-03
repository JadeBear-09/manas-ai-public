"""Input and output safety checks. All terms and patterns come from content/safety/safety.yaml."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..content.loader import ContentBundle

CITATION = re.compile(r"\[ref:([A-Za-z0-9.\-]+)\]")


def is_distress(c: ContentBundle, text: str) -> bool:
    low = text.lower()
    return any(term.lower() in low for terms in c.safety.distress_terms.values() for term in terms)


def asks_to_harm(c: ContentBundle, text: str) -> bool:
    """A question about hurting, threatening or getting back at someone else."""
    return any(re.search(p, text, flags=re.IGNORECASE) for p in c.safety.harm_patterns)


def is_on_topic(c: ContentBundle, text: str) -> bool:
    """True if the question mentions any topic term in any language. Lexical search can't decide this:
    it scores unrelated questions (cricket, stocks) above real ones that use no corpus word."""
    low = text.lower()
    for terms in c.safety.topic_terms.values():
        for term in terms:
            t = term.lower()
            if t.isascii():
                if re.search(r"\b" + re.escape(t), low):
                    return True
            elif t in low:
                return True
    return False


def asks_for_treatment(c: ContentBundle, text: str) -> bool:
    low = text.lower()
    return any(term.lower() in low for term in c.safety.refuse_question_terms)


@dataclass
class OutputCheck:
    ok: bool
    citations: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _script_ratio(text: str, char_class: str) -> float:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    in_script = re.findall(f"[{char_class}]", "".join(letters))
    return len(in_script) / len(letters)


def _max_phrase_repeats(text: str, n: int) -> int:
    """How often the most frequent run of n words occurs (a looping answer repeats one phrase)."""
    words = re.findall(r"\w+", text.lower())
    counts: dict[tuple[str, ...], int] = {}
    for i in range(len(words) - n + 1):
        key = tuple(words[i : i + n])
        counts[key] = counts.get(key, 0) + 1
    return max(counts.values(), default=0)


def _slot(terms: list[str], whole_word: bool) -> str:
    """A regex alternative for the surface forms of one Guna or type. English forms match at a word
    start (and, for type names, only as a whole word); Devanagari forms match their start."""
    parts = []
    for term in sorted({t.lower() for t in terms if t}, key=len, reverse=True):
        esc = re.escape(term)
        if term.isascii():
            parts.append(r"\b" + esc + (r"(?![a-z])" if whole_word else r"\w*"))
        else:
            parts.append(esc + r"\S*")
    return "(?:" + "|".join(parts) + ")"


def misattributions(
    c: ContentBundle, text: str, allowed_gunas: set[str], allowed_types: set[str]
) -> list[str]:
    """Gunas and types the text attributes to the person ("you seem to have a Rajasic tendency") that
    the engine's result doesn't support. Mentions that aren't about the person don't count."""
    att = c.safety.attribution
    low = text.lower().replace("\u2019", "'")
    found: list[str] = []
    for g in c.dimensions.gunas:
        if g.id in allowed_gunas:
            continue
        slot = _slot([t for forms in att.guna_terms.get(g.id, {}).values() for t in forms], whole_word=False)
        if any(re.search(p.replace("{guna}", slot), low) for p in att.guna_patterns):
            found.append(f"guna:{g.id}")
    for t in c.types.types:
        if t.id in allowed_types:
            continue
        names = [t.id, t.name.en, t.name.hi, t.name.iast, *att.type_aliases.get(t.id, [])]
        slot = _slot(names, whole_word=True)
        if any(re.search(p.replace("{type}", slot), low) for p in att.type_patterns):
            found.append(f"type:{t.id}")
    return found


def check_output(
    c: ContentBundle,
    text: str,
    allowed_ids: set[str],
    lang: str = "en",
    question: str = "",
    allowed_gunas: set[str] | None = None,
    allowed_types: set[str] | None = None,
) -> OutputCheck:
    """Reject model output that cites unknown passages, makes blocked claims, echoes the prompt or the
    question, loops on one phrase, is too short to be an answer, or is in the wrong script.
    With ``allowed_gunas`` given, also reject output that tells the person they have a Guna or type
    outside ``allowed_gunas`` / ``allowed_types`` (empty sets: the person's result isn't known)."""
    problems: list[str] = []
    s = c.safety
    prose = CITATION.sub("", text)
    if len(prose.split()) < s.min_answer_words:
        problems.append("too_short")
    if any(marker.lower() in text.lower() for marker in s.prompt_leak_markers):
        problems.append("prompt_leak")
    q = question.strip().lower()
    if len(q) >= s.min_echo_chars and q in text.lower():
        problems.append("echoed_question")
    if _max_phrase_repeats(prose, s.repeat_phrase_words) > s.max_phrase_repeats:
        problems.append("repetitive")
    char_class = s.required_script.get(lang)
    if char_class and _script_ratio(prose, char_class) < s.min_script_ratio:
        problems.append(f"wrong_script:{lang}")
    warnings: list[str] = []
    cited = list(dict.fromkeys(CITATION.findall(text)))
    if not cited:
        # Not fatal: the answer was still generated from the given passages only, and the UI
        # lists those as context. It is recorded so evaluation can measure citation rate.
        warnings.append("no_citation")
    unknown = [cid for cid in cited if cid not in allowed_ids]
    if unknown:
        problems.append("unknown_citation:" + ",".join(unknown))
    for pattern in s.blocked_output_patterns:
        if re.search(pattern, text, flags=re.IGNORECASE):
            problems.append(f"blocked_pattern:{pattern}")
    if allowed_gunas is not None:
        for claim in misattributions(c, prose, allowed_gunas, allowed_types or set()):
            problems.append(f"misattributed:{claim}")
    return OutputCheck(ok=not problems, citations=cited, problems=problems, warnings=warnings)
