"use client";

import { Fragment, useEffect, useState } from "react";
import type { AssessmentResult, PortraitKeys } from "@/lib/api";
import { fill, useContent } from "@/lib/content";
import { Chakra } from "../Chakra";
import { useShell } from "../Shell";
import { gunaColor, gunaText } from "../ui";

const CITATION = /\[ref:([A-Za-z0-9.\-]+)\]/g;

/** Renders model or template text, turning [ref:ID] markers into source chips. */
export function CitedText({ text, className = "" }: { text: string; className?: string }) {
  const { openPassage } = useShell();
  const parts: (string | { ref: string })[] = [];
  let last = 0;
  for (const m of text.matchAll(CITATION)) {
    parts.push(text.slice(last, m.index));
    parts.push({ ref: m[1] });
    last = (m.index ?? 0) + m[0].length;
  }
  parts.push(text.slice(last));
  return (
    <p className={`whitespace-pre-line leading-relaxed ${className}`}>
      {parts.map((p, i) =>
        typeof p === "string" ? (
          <Fragment key={i}>{p}</Fragment>
        ) : (
          <SourceChip key={i} id={p.ref} onClick={() => openPassage(p.ref)} />
        ),
      )}
    </p>
  );
}

export function SourceChip({ id, onClick }: { id: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="mx-0.5 inline-flex translate-y-[-1px] items-center rounded-full border border-accent/40 bg-accent/10 px-2 py-0.5 align-middle font-sans text-[11px] font-medium text-accent transition hover:bg-accent/20"
    >
      {id}
    </button>
  );
}

export function GunaBars({ result }: { result: AssessmentResult }) {
  const { bundle, t } = useContent();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(id);
  }, []);
  if (!bundle) return null;
  const ratio = bundle.gunas
    .map((g) => {
      const s = result.gunas.find((x) => x.guna === g.id);
      return s?.percent ?? Math.round((s?.share ?? 0) * 100);
    })
    .join(" : ");
  return (
    <div className="space-y-4">
      <p className="rounded-2xl bg-surface-2 px-4 py-3 text-center">
        <span className="block text-xs font-medium uppercase tracking-wider text-muted">{t("result.ratio")}</span>
        <span className="mt-1 block font-serif text-2xl tabular-nums">{ratio}</span>
        <span className="block text-xs text-muted">{bundle.gunas.map((g) => g.name).join(" : ")}</span>
      </p>
      {bundle.gunas.map((g) => {
        const s = result.gunas.find((x) => x.guna === g.id);
        const pct = s?.percent ?? Math.round((s?.share ?? 0) * 100);
        const dominant = result.dominant_gunas.includes(g.id);
        return (
          <div key={g.id}>
            <div className="mb-1.5 flex items-baseline justify-between">
              <span className="flex items-center gap-2">
                <span className={`font-serif text-lg ${gunaText[g.id] ?? ""}`}>{g.name}</span>
                {dominant && (
                  <span className="rounded-full bg-surface-2 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-muted">
                    {t("result.dominant")}
                  </span>
                )}
              </span>
              <span className="tabular-nums text-sm text-muted">{pct}%</span>
            </div>
            <div className="h-2.5 overflow-hidden rounded-full bg-line/70">
              <div
                className={`h-full rounded-full ${gunaColor[g.id] ?? "bg-primary"} transition-[width] duration-1000 ease-[var(--ease-calm)]`}
                style={{ width: ready ? `${pct}%` : "0%" }}
              />
            </div>
            <p className="mt-1 text-xs text-muted">{g.gist}</p>
          </div>
        );
      })}
    </div>
  );
}

export function WhyResult({ result }: { result: AssessmentResult }) {
  const { bundle, t } = useContent();
  if (!bundle) return null;
  const items = Object.fromEntries(bundle.questionnaire.items.map((i) => [i.id, i]));
  const label = Object.fromEntries(bundle.questionnaire.scale.map((s) => [s.value, s.label]));
  return (
    <details className="group rounded-3xl border border-line bg-surface p-5 sm:p-6">
      <summary className="flex cursor-pointer list-none items-center justify-between font-medium">
        {t("result.why_title")}
        <span className="text-muted transition group-open:rotate-45">+</span>
      </summary>
      <p className="mt-4 text-sm text-muted">{t("result.why_intro")}</p>
      <div className="mt-4 space-y-5">
        {bundle.gunas.map((g) => (
          <div key={g.id}>
            <p className={`mb-2 font-serif ${gunaText[g.id] ?? ""}`}>{g.name}</p>
            <ul className="space-y-2">
              {(result.trace[g.id] ?? []).map((tr) => (
                <li key={tr.item_id} className="rounded-2xl bg-surface-2/70 px-4 py-3 text-sm">
                  <p>{items[tr.item_id]?.text}</p>
                  <p className="mt-1 text-xs text-muted">
                    {t("result.you_answered")}: {label[tr.answer]} · {Math.round(tr.contribution * 100)}%
                  </p>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="mt-6">
        <p className="mb-2 text-sm font-medium">{t("result.matches_title")}</p>
        <ul className="space-y-1.5">
          {result.matches.map((m) => (
            <li key={m.type_id} className="flex items-center gap-3 text-sm">
              <span className="w-28 shrink-0">{bundle.types[m.type_id]?.name}</span>
              <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-line/70">
                <span
                  className={`block h-full rounded-full ${gunaColor[m.guna] ?? "bg-primary"}`}
                  style={{ width: `${Math.round(m.similarity * 100)}%` }}
                />
              </span>
              <span className="w-16 shrink-0 text-right tabular-nums text-xs text-muted">
                {Math.round(m.similarity * 100)}% {t("result.similarity")}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </details>
  );
}

export function Breathe() {
  const { t } = useContent();
  const [on, setOn] = useState(false);
  const [phase, setPhase] = useState<"in" | "out">("in");
  useEffect(() => {
    if (!on) return;
    setPhase("in");
    const id = window.setInterval(() => setPhase((p) => (p === "in" ? "out" : "in")), 4000);
    return () => window.clearInterval(id);
  }, [on]);
  return (
    <div className="flex flex-col items-center rounded-3xl border border-line bg-surface p-6 text-center">
      <p className="font-serif text-lg">{t("breathe.title")}</p>
      {/* A lotus that opens on the in-breath and closes on the out-breath; static under reduced motion. */}
      <div
        className="mt-6 size-36"
        style={on ? { animation: "breathe 8s var(--ease-calm) infinite" } : { transform: "scale(0.72)" }}
      >
        <Chakra petals={12} inner="dot" rings={1} color="var(--primary)" size="100%" strokeWidth={1.4} />
      </div>
      <p className="mb-5 mt-3 h-5 text-sm font-medium" aria-live="polite">
        {on ? (phase === "in" ? t("breathe.inhale") : t("breathe.exhale")) : ""}
      </p>
      <button
        type="button"
        onClick={() => setOn((v) => !v)}
        className="rounded-full border border-line px-5 py-2 text-sm transition hover:border-ink/30"
      >
        {on ? t("breathe.stop") : t("breathe.start")}
      </button>
    </div>
  );
}

export function Portrait({ keys }: { keys: PortraitKeys | null }) {
  const { bundle, t } = useContent();
  if (!bundle || !keys || keys.lead.length === 0) return null;
  const p = bundle.portrait;
  const gunaName = (id: string) => bundle.gunas.find((g) => g.id === id)?.name ?? id;
  const [g1, g2, g3] = keys.lead.map(gunaName);
  const lead = g3
    ? fill(p.all_balanced, { a: g1, b: g2, c: g3 })
    : g2
      ? fill(p.co_dominant, { a: g1, b: g2 })
      : p.lead[keys.lead[0]];
  const [a, b] = keys.strengths.map((f) => p.strengths[f]);
  const strengths = b ? fill(p.strengths_two, { a, b }) : a ? fill(p.strengths_one, { a }) : p.strengths_none;
  const growth = keys.growth[0] ? fill(p.growth_one, { a: p.growth[keys.growth[0]] }) : p.growth_none;
  return (
    <section className="rounded-3xl border border-line bg-surface p-5 sm:p-7">
      <h2 className="mb-3 font-serif text-xl">{t("result.portrait_title")}</h2>
      <p className="leading-relaxed">
        {lead} {strengths} {growth}
      </p>
    </section>
  );
}
