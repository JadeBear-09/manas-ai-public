"""Cross-file content rules. Returns a list of human-readable problems (empty = valid)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from .loader import ContentBundle
from .schemas import PORTRAIT_LINES


def _missing_langs(text: dict[str, str], langs: Iterable[str]) -> list[str]:
    return [lang for lang in langs if not str(text.get(lang, "")).strip()]


def _flatten_keys(tree: dict[str, Any], prefix: str = "") -> set[str]:
    keys: set[str] = set()
    for key, value in tree.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            keys |= _flatten_keys(value, path)
        else:
            keys.add(path)
    return keys


def validate(c: ContentBundle) -> list[str]:
    problems: list[str] = []
    langs = c.manifest.languages
    gunas = set(c.gunas)
    facets = set(c.facets)
    domains = {d.id for d in c.dimensions.domains}
    passages = c.passages_by_id

    def need_langs(where: str, text: dict[str, str]) -> None:
        for lang in _missing_langs(text, langs):
            problems.append(f"{where}: missing '{lang}' text")

    if c.manifest.default_language not in langs:
        problems.append("manifest: default_language is not in languages")

    # ── questionnaire ↔ weights ──
    q = c.questionnaire
    scale_values = sorted(label.value for label in q.scale.labels)
    if scale_values != list(range(q.scale.min, q.scale.max + 1)):
        problems.append("questionnaire.scale: labels must cover every value from min to max")
    need_langs("questionnaire.instruction", q.instruction)
    ad = c.thresholds.adaptive
    if ad is not None:
        if ad.min_items > len(q.items):
            problems.append("thresholds.adaptive.min_items is larger than the number of items")
        if ad.stable_for > ad.min_items:
            problems.append("thresholds.adaptive.stable_for must not exceed min_items")

    item_ids = [i.id for i in q.items]
    if len(item_ids) != len(set(item_ids)):
        problems.append("questionnaire: duplicate item ids")
    for item in q.items:
        if item.domain not in domains:
            problems.append(f"{item.id}: unknown domain '{item.domain}'")
        need_langs(item.id, item.text)
        w = c.weights.items.get(item.id)
        if w is None:
            problems.append(f"{item.id}: no entry in scoring/weights.yaml")
            continue
        if not w.guna or all(v == 0 for v in w.guna.values()):
            problems.append(f"{item.id}: needs at least one non-zero guna weight")
        for g in w.guna:
            if g not in gunas:
                problems.append(f"{item.id}: unknown guna '{g}' in weights")
        for f in w.facet:
            if f not in facets:
                problems.append(f"{item.id}: unknown facet '{f}' in weights")
    for wid in c.weights.items:
        if wid not in item_ids:
            problems.append(f"weights: '{wid}' has no matching questionnaire item")

    # every facet and guna must be measurable by at least one item
    for g in gunas:
        if not any(w.guna.get(g) for w in c.weights.items.values()):
            problems.append(f"guna '{g}' is not measured by any item")
    for f in facets:
        if not any(w.facet.get(f) for w in c.weights.items.values()):
            problems.append(f"facet '{f}' is not measured by any item")

    for a, b in c.thresholds.quality.opposite_pairs:
        for iid in (a, b):
            if iid not in item_ids:
                problems.append(f"thresholds.quality.opposite_pairs: unknown item '{iid}'")

    # ── types ──
    type_ids = [t.id for t in c.types.types]
    if len(type_ids) != len(set(type_ids)):
        problems.append("types: duplicate type ids")
    for t in c.types.types:
        if t.guna not in gunas:
            problems.append(f"type {t.id}: unknown guna '{t.guna}'")
        if t.classical_ref not in passages:
            problems.append(f"type {t.id}: classical_ref '{t.classical_ref}' is not in the corpus")
        need_langs(f"type {t.id}.summary", t.summary)
        if not t.profile:
            problems.append(f"type {t.id}: empty profile")
        for f, v in t.profile.items():
            if f not in facets:
                problems.append(f"type {t.id}: unknown facet '{f}' in profile")
            if not 0 <= v <= 1:
                problems.append(f"type {t.id}: profile value for '{f}' must be within 0..1")

    # ── corpus ──
    seen: set[str] = set()
    for p in c.corpus:
        if p.id in seen:
            problems.append(f"corpus: duplicate passage id '{p.id}'")
        seen.add(p.id)
        need_langs(f"passage {p.id}.translation", p.translation)
        if not p.sanskrit.strip():
            problems.append(f"passage {p.id}: empty Sanskrit text")

    # ── recommendations ──
    r = c.recommendations
    rec_ids = {x.id for x in r.library}
    diets = {d.id for d in r.diets}
    conditions = {x.id for x in r.conditions}
    for opt in [*r.diets, *r.conditions]:
        need_langs(f"constraint option {opt.id}", opt.label)
    for rec in r.library:
        need_langs(f"recommendation {rec.id}.title", rec.title)
        need_langs(f"recommendation {rec.id}.text", rec.text)
        need_langs(f"recommendation {rec.id}.why", rec.why)
        if not rec.sources:
            problems.append(f"recommendation {rec.id}: needs at least one source passage")
        for s in rec.sources:
            if s not in passages:
                problems.append(f"recommendation {rec.id}: source '{s}' is not in the corpus")
        for x in rec.contraindications:
            if x not in conditions:
                problems.append(f"recommendation {rec.id}: unknown condition '{x}'")
        for x in rec.excludes_diets:
            if x not in diets:
                problems.append(f"recommendation {rec.id}: unknown diet '{x}'")
    for rule in r.rules:
        for rid in rule.recommend:
            if rid not in rec_ids:
                problems.append(f"rule {rule.id}: unknown recommendation '{rid}'")
        cond = rule.when
        for g in cond.guna_dominant or []:
            if g not in gunas:
                problems.append(f"rule {rule.id}: unknown guna '{g}'")
        for f in [*(cond.facet_high or []), *(cond.facet_low or [])]:
            if f not in facets:
                problems.append(f"rule {rule.id}: unknown facet '{f}'")
        for tid in cond.type_in or []:
            if tid not in type_ids:
                problems.append(f"rule {rule.id}: unknown type '{tid}'")
    for rid in r.plan_foundation:
        if rid not in rec_ids:
            problems.append(f"plan_foundation: unknown recommendation '{rid}'")

    # every plan category needs a UI label in every language
    for cat in sorted({x.category for x in r.library}):
        for lang in langs:
            if not c.i18n.get(lang, {}).get("plan", {}).get("categories", {}).get(cat):
                problems.append(f"i18n {lang}: plan.categories.{cat} is missing")

    # ── portrait ──
    pt = c.portrait
    for g in gunas:
        if g not in pt.lead:
            problems.append(f"portrait.lead: no line for guna '{g}'")
    for g, text in pt.lead.items():
        if g not in gunas:
            problems.append(f"portrait.lead: unknown guna '{g}'")
        need_langs(f"portrait.lead.{g}", text)
    for name in PORTRAIT_LINES:
        need_langs(f"portrait.{name}", getattr(pt, name))
    for group, phrases in (("strengths", pt.strengths), ("growth", pt.growth)):
        for f, text in phrases.items():
            if f not in facets:
                problems.append(f"portrait.{group}: unknown facet '{f}'")
            need_langs(f"portrait.{group}.{f}", text)
    for s_facet, against in pt.conflicts.items():
        if s_facet not in pt.strengths:
            problems.append(f"portrait.conflicts: '{s_facet}' is not a strength facet")
        for g_facet in against:
            if g_facet not in pt.growth:
                problems.append(f"portrait.conflicts.{s_facet}: '{g_facet}' is not a growth facet")
    # Each sentence template must carry exactly the blanks the web app fills in.
    blanks = {
        "co_dominant": "ab",
        "all_balanced": "abc",
        "strengths_two": "ab",
        "strengths_one": "a",
        "growth_one": "a",
    }
    for name in PORTRAIT_LINES:
        want = {f"{{{x}}}" for x in blanks.get(name, "")}
        for lang, text in getattr(pt, name).items():
            have = set(re.findall(r"\{\w+\}", text))
            if have != want:
                problems.append(f"portrait.{name}.{lang}: blanks {sorted(have)} should be {sorted(want)}")
    for f in set(pt.strengths) & set(pt.growth):
        problems.append(f"portrait: facet '{f}' is listed as both a strength and a growth area")
    # The growth line promises the plan has practices for it, so every growth facet needs a rule.
    if pt.growth_min < r.facet_high_threshold:
        problems.append("portrait.growth_min must be at least recommendations.facet_high_threshold")
    for f in pt.growth:
        if not any(f in (rule.when.facet_high or []) for rule in r.rules):
            problems.append(f"portrait.growth: no recommendation rule fires on high '{f}'")

    # ── safety ──
    safety = c.safety
    need_langs("safety.disclaimer", safety.disclaimer)
    need_langs("safety.distress_message", safety.distress_message)
    need_langs("safety.refusal_message", safety.refusal_message)
    need_langs("safety.wellbeing_check", safety.wellbeing_check)
    need_langs("safety.harm_message", safety.harm_message)
    need_langs("safety.off_topic_message", safety.off_topic_message)
    for pattern in safety.harm_patterns:
        try:
            re.compile(pattern)
        except re.error as exc:
            problems.append(f"safety.harm_patterns: bad regex {pattern!r}: {exc}")
    if not safety.helplines:
        problems.append("safety: at least one helpline is required")
    for lang in langs:
        if not safety.distress_terms.get(lang):
            problems.append(f"safety.distress_terms: no terms for '{lang}'")
        if not safety.topic_terms.get(lang):
            problems.append(f"safety.topic_terms: no terms for '{lang}'")
    att = safety.attribution
    guna_ids = {g.id for g in c.dimensions.gunas}
    if set(att.guna_terms) != guna_ids:
        problems.append(f"safety.attribution.guna_terms: ids must be exactly {sorted(guna_ids)}")
    for guna, by_lang in att.guna_terms.items():
        for lang in langs:
            if not by_lang.get(lang):
                problems.append(f"safety.attribution.guna_terms.{guna}: no forms for '{lang}'")
    for type_id in att.type_aliases:
        if type_id not in c.types_by_id:
            problems.append(f"safety.attribution.type_aliases: unknown type '{type_id}'")
    for field, placeholder in (("guna_patterns", "{guna}"), ("type_patterns", "{type}")):
        for pattern in getattr(att, field):
            if placeholder not in pattern:
                problems.append(f"safety.attribution.{field}: {pattern!r} has no {placeholder}")
            try:
                re.compile(pattern.replace(placeholder, "x"))
            except re.error as exc:
                problems.append(f"safety.attribution.{field}: bad regex {pattern!r}: {exc}")
    for pattern in safety.blocked_output_patterns:
        try:
            re.compile(pattern)
        except re.error as exc:
            problems.append(f"safety.blocked_output_patterns: bad regex {pattern!r}: {exc}")

    # ── prompts and i18n ──
    pr = c.prompts
    for name in (
        "context",
        "context_general",
        "explain",
        "chat",
        "chat_followup",
        "history_question",
        "history_answer",
        "result_line",
        "template_explanation",
    ):
        need_langs(f"prompts.{name}", getattr(pr, name))
    for lang in langs:
        for placeholder in ("{result}", "{passages}"):
            if placeholder not in pr.context.get(lang, ""):
                problems.append(f"prompts.context.{lang}: missing placeholder {placeholder}")
        if "{passages}" not in pr.context_general.get(lang, ""):
            problems.append(f"prompts.context_general.{lang}: missing placeholder {{passages}}")
        if "{result}" in pr.context_general.get(lang, ""):
            problems.append(f"prompts.context_general.{lang}: must not include the result ({{result}})")
        if "{question}" not in pr.chat.get(lang, ""):
            problems.append(f"prompts.chat.{lang}: missing placeholder {{question}}")
        for name, placeholders in (
            ("chat_followup", ("{history}", "{question}")),
            ("history_question", ("{q}",)),
            ("history_answer", ("{a}",)),
        ):
            for placeholder in placeholders:
                if placeholder not in getattr(pr, name).get(lang, ""):
                    problems.append(f"prompts.{name}.{lang}: missing placeholder {placeholder}")
        missing_kinds = {"clear", "leaning", "mixed", "unclear"} - set(pr.kind_names.get(lang, {}))
        if missing_kinds:
            problems.append(f"prompts.kind_names.{lang}: missing {sorted(missing_kinds)}")
    for lang, char_class in safety.required_script.items():
        try:
            re.compile(f"[{char_class}]")
        except re.error as exc:
            problems.append(f"safety.required_script.{lang}: bad character class: {exc}")

    for lang in langs:
        if lang not in c.i18n:
            problems.append(f"i18n: missing i18n/{lang}.yaml")
    base = c.i18n.get(c.manifest.default_language)
    if base:
        base_keys = _flatten_keys(base)
        for lang, tree in c.i18n.items():
            for key in sorted(base_keys - _flatten_keys(tree)):
                problems.append(f"i18n/{lang}.yaml: missing key '{key}'")

    return problems
