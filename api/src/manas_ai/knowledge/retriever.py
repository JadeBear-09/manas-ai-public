"""Retrieval over the classical corpus.

Two paths:

* **Structured**: an assessment result points straight at the passages that define it (the
  matched type's verse, the three-satva verse, Guna-tagged passages). No search is needed and
  nothing can be "missed".
* **Lexical (BM25)**: for free-text questions, over English, Hindi and IAST text plus tags.
  Tokenisation keeps Devanagari combining marks, so Hindi words stay whole.

A dense-embedding index can be added behind the same ``search`` signature.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from ..content.loader import ContentBundle
from ..content.schemas import Passage
from ..scoring.models import AssessmentResult

_TOKEN = re.compile(r"[\w\u0900-\u097F]+")  # \w plus the Devanagari block, so matras stay attached
_STOP_EN = (
    "the a an of and or to in is are be for with on by what how why "
    "my me i do does it this that as at should can you your "
    "say says said about tell please"  # question filler, which otherwise matches passages at random
)
_STOP_HI = "है हैं का की के को में और से क्या कैसे मेरा मेरी यह"
_STOP = set(_STOP_EN.split()) | set(_STOP_HI.split())


_SUFFIXES = ("ations", "ation", "ating", "ness", "ing", "ed", "es", "s")


def stem(token: str) -> str:
    """Light English suffix stripping, so "procrastinating" meets the tag "procrastination" and "doshas"
    meets "dosha". Applied to queries and passages alike; Devanagari tokens are left whole."""
    if not token.isascii():
        return token
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            if suffix == "s" and token[-2] in "su":  # "stress", "focus", "anxious" are not plurals
                continue
            return token[: -len(suffix)]
    return token


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in (m.group(0).lower() for m in _TOKEN.finditer(text)) if t not in _STOP]


def _document(p: Passage) -> str:
    return " ".join([*p.translation.values(), p.transliteration, " ".join(p.tags), p.text_name, p.section])


TAG_WEIGHT = 2.0
"""Extra weight for a query word that is one of a passage's tags. Tags name what a passage is about, so a
passage tagged "sleep" ranks above a type description that mentions sleep in passing (eval/answers.py)."""


@dataclass
class Hit:
    passage: Passage
    score: float


class Retriever:
    def __init__(
        self, content: ContentBundle, k1: float = 1.5, b: float = 0.75, tag_weight: float = TAG_WEIGHT
    ) -> None:
        self.content = content
        self.k1, self.b, self.tag_weight = k1, b, tag_weight
        self.docs = [Counter(tokenize(_document(p))) for p in content.corpus]
        self.tags = [set(tokenize(" ".join(p.tags))) for p in content.corpus]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg_len = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0.0
        df: Counter[str] = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 4) -> list[Hit]:
        terms = tokenize(query)
        hits: list[Hit] = []
        for p, doc, tags, length in zip(self.content.corpus, self.docs, self.tags, self.lengths, strict=True):
            s = 0.0
            for t in terms:
                f = doc.get(t)
                if not f:
                    continue
                norm = self.k1 * (1 - self.b + self.b * length / (self.avg_len or 1))
                s += self.idf[t] * f * (self.k1 + 1) / (f + norm)
                if t in tags:
                    s += self.tag_weight * self.idf[t]
            if s > 0:
                hits.append(Hit(p, s))
        return sorted(hits, key=lambda h: h.score, reverse=True)[:k]

    def for_result(self, result: AssessmentResult) -> list[Passage]:
        """Passages that directly ground an assessment result, most specific first."""
        by_id = self.content.passages_by_id
        ids: list[str] = []
        # An unclear result names no type, so it gets no type's verse (the engine never forces a type).
        for tid in result.classification.types:
            ids.append(self.content.types_by_id[tid].classical_ref)
        for p in self.content.corpus:
            if "satva_classes" in p.tags:
                ids.append(p.id)
        for g in result.dominant_gunas:
            ids.extend(p.id for p in self.content.corpus if f"guna:{g}" in p.tags)
        unique = dict.fromkeys(i for i in ids if i in by_id)
        return [by_id[i] for i in unique]

    def for_question(
        self, result: AssessmentResult, question: str, k: int
    ) -> tuple[list[Passage], list[Passage]]:
        """Best lexical matches for the question, and the passages that ground the result itself."""
        hits = [h.passage for h in self.search(question, k=k)]
        grounding = [p for p in self.for_result(result)[:2] if p not in hits]
        return hits, grounding
