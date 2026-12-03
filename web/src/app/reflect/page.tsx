"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Breathe } from "@/components/result/parts";
import { Button } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useContent } from "@/lib/content";
import { clearProgress, loadConsent, loadProgress, saveLastResult, saveProgress } from "@/lib/session";

type Wellbeing = boolean | null | undefined; // undefined = not answered yet

function Chips({
  options,
  selected,
  onToggle,
}: {
  options: { id: string; label: string }[];
  selected: string[];
  onToggle: (id: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((o) => {
        const on = selected.includes(o.id);
        return (
          <button
            key={o.id}
            type="button"
            aria-pressed={on}
            onClick={() => onToggle(o.id)}
            className={`rounded-full border px-4 py-2 text-sm transition ${on ? "border-primary bg-primary-soft text-ink" : "border-line bg-surface text-muted hover:text-ink"}`}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

export default function Reflect() {
  const { bundle, lang, t } = useContent();
  const router = useRouter();
  const items = useMemo(() => bundle?.questionnaire.items ?? [], [bundle]);
  const scale = useMemo(() => bundle?.questionnaire.scale ?? [], [bundle]);

  const adaptive = bundle?.questionnaire.adaptive ?? false;
  const byId = useMemo(() => Object.fromEntries(items.map((i) => [i.id, i])), [items]);

  const [index, setIndex] = useState(0);
  // Adaptive mode: the items asked so far, in order; the API picks each next one. Fixed mode: all items.
  const [order, setOrder] = useState<string[]>([]);
  const [finished, setFinished] = useState(false);
  const [confidence, setConfidence] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const asking = useRef(false);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [seconds, setSeconds] = useState<Record<string, number>>({});
  const [resumed, setResumed] = useState(false);
  const [diets, setDiets] = useState<string[]>([]);
  const [conditions, setConditions] = useState<string[]>([]);
  const [wellbeing, setWellbeing] = useState<Wellbeing>(undefined);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // A pause screen after every `break_every` answers; each boundary is shown once per sitting.
  const [onBreak, setOnBreak] = useState(false);
  const breaksSeen = useRef<Set<number>>(new Set());
  const shownAt = useRef<number>(0);
  const breakEvery = bundle?.questionnaire.break_every ?? 0;

  // Resume saved progress (once the content is loaded); send people without consent back to the consent page.
  useEffect(() => {
    if (!bundle || loaded) return;
    if (!loadConsent()) {
      router.replace("/begin");
      return;
    }
    const saved = loadProgress();
    if (saved && Object.keys(saved.answers).length) {
      setAnswers(saved.answers);
      setSeconds(saved.seconds);
      if (adaptive) {
        const asked = saved.order ?? items.filter((i) => i.id in saved.answers).map((i) => i.id);
        setOrder(asked);
        setIndex(Math.min(saved.index, asked.length));
      } else {
        const first = items.findIndex((i) => !(i.id in saved.answers));
        setIndex(saved.order ? (first === -1 ? items.length : first) : saved.index);
      }
      setResumed(true);
    }
    setLoaded(true);
  }, [bundle, loaded, router, adaptive, items]);

  const seq = useMemo(() => (adaptive ? order : items.map((i) => i.id)), [adaptive, order, items]);

  // Adaptive: when every asked item is answered, ask the API for the next one. If that fails (offline,
  // rate limit), carry on in the fixed order, so the questionnaire never gets stuck.
  const finishedRef = useRef(false);
  const fetchNext = useCallback(
    (given: Record<string, number>, asked: string[]) => {
      if (asking.current) return;
      asking.current = true;
      const fallback = () => {
        const next = items.find((i) => !(i.id in given))?.id;
        if (next) setOrder((o) => [...o, next]);
        else setFinished(true);
      };
      api
        .nextQuestion(given, asked)
        .then((step) => {
          setConfidence(step.progress);
          if (step.done || !step.next_item) {
            finishedRef.current = true;
            setOnBreak(false); // a stop on a pause boundary goes straight to the last page
            setFinished(true);
          } else if (step.next_item in given) fallback();
          else setOrder((o) => [...o, step.next_item as string]);
        })
        .catch(fallback)
        .finally(() => {
          asking.current = false;
        });
    },
    [items],
  );
  // Covers the first question and a resume; during the questionnaire `choose` starts the request early.
  useEffect(() => {
    if (adaptive && loaded && !finished && index >= order.length) fetchNext(answers, order);
  }, [adaptive, loaded, finished, index, order, answers, fetchNext]);

  useEffect(() => {
    shownAt.current = performance.now();
  }, [index]);

  const done = adaptive ? finished : index >= items.length;
  const item = index < seq.length ? byId[seq[index]] : undefined;

  const choose = useCallback(
    (value: number) => {
      if (!item) return;
      const nextAnswers = { ...answers, [item.id]: value };
      const nextSeconds = { ...seconds, [item.id]: (performance.now() - shownAt.current) / 1000 };
      setAnswers(nextAnswers);
      setSeconds(nextSeconds);
      saveProgress({ answers: nextAnswers, seconds: nextSeconds, index: index + 1, order: adaptive ? order : undefined });
      const next = index + 1;
      // Ask for the next item now, so the request overlaps the answer animation instead of following it.
      if (adaptive && next >= order.length) {
        finishedRef.current = false;
        fetchNext(nextAnswers, order);
      }
      const pause = breakEvery > 0 && next % breakEvery === 0 && next < items.length && !breaksSeen.current.has(next);
      if (pause) breaksSeen.current.add(next);
      window.setTimeout(() => {
        setIndex(next);
        if (pause && !finishedRef.current) setOnBreak(true);
      }, 220);
    },
    [answers, seconds, index, item, breakEvery, items.length, adaptive, order, fetchNext],
  );

  const endBreak = useCallback(() => {
    setOnBreak(false);
    // The answer timer feeds the "too fast" quality flag, so the pause must not count towards the next item.
    shownAt.current = performance.now();
  }, []);

  useEffect(() => {
    if (done) return;
    const onKey = (e: KeyboardEvent) => {
      if (onBreak) {
        if (e.key === "Enter") endBreak();
        return;
      }
      const n = Number(e.key);
      if (scale.some((s) => s.value === n)) choose(n);
      if (e.key === "Backspace" || e.key === "ArrowLeft") setIndex((i) => Math.max(0, i - 1));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [choose, done, scale, onBreak, endBreak]);

  // The model's GPU sleeps after 2 minutes idle and takes about 90 s to start. Waking it at each pause
  // and on the last page means the result's explanation usually comes from AyurParam, not the template.
  const llmEnabled = bundle?.llm_enabled ?? false;
  useEffect(() => {
    if (llmEnabled && (onBreak || done)) void api.warmModel();
  }, [llmEnabled, onBreak, done]);

  if (!bundle) return null;

  const submit = async () => {
    const consent = loadConsent();
    if (!consent) return router.replace("/begin");
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.createAssessment({
        answers,
        seconds,
        language: lang,
        consent,
        preferences: { diets, conditions },
        wellbeing_low: wellbeing ?? null,
      });
      clearProgress();
      saveLastResult(res.id);
      router.push(`/result/${res.id}${res.show_support ? "?support=1" : ""}`);
    } catch (e) {
      // 429: the API's per-visitor or daily limit; its English detail is replaced by the UI text.
      if (e instanceof ApiError && e.status === 429) setError(t("common.rate_limited"));
      else setError(e instanceof Error ? e.message : t("common.error"));
      setSubmitting(false);
    }
  };

  const toggle = (list: string[], set: (v: string[]) => void) => (id: string) =>
    set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);

  const progress = adaptive ? (done ? 1 : confidence) : Math.min(index, items.length) / items.length;
  const answeredCount = Object.keys(answers).length;

  return (
    <div className="mx-auto max-w-xl">
      <div className="mb-10">
        <div className="mb-2 flex items-center justify-between text-xs text-muted">
          <span className="font-medium uppercase tracking-wider">
            {done ? t("quiz.prefs_title") : onBreak ? t("quiz.break_label") : item?.domain_name}
          </span>
          <span>
            {adaptive
              ? done
                ? t("quiz.answered_adaptive", { n: answeredCount })
                : t("quiz.progress_adaptive", { n: onBreak ? index : index + 1 })
              : t("quiz.progress", { n: onBreak ? index : Math.min(index + 1, items.length), total: items.length })}
          </span>
        </div>
        <div
          className="h-1 overflow-hidden rounded-full bg-line"
          role="progressbar"
          aria-label={adaptive ? t("quiz.confidence") : undefined}
          aria-valuenow={Math.round(progress * 100)}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div className="h-full rounded-full bg-accent transition-[width] duration-500 ease-[var(--ease-calm)]" style={{ width: `${progress * 100}%` }} />
        </div>
        {adaptive && !done && <p className="mt-1.5 text-right text-[11px] text-muted">{t("quiz.confidence")}</p>}
        {resumed && index > 0 && !done && <p className="mt-3 text-sm text-muted">{t("quiz.resume")}</p>}
      </div>

      {!done && onBreak && (
        <div className="animate-rise text-center">
          <h1 className="font-serif text-3xl">
            {adaptive ? t("quiz.break_title_adaptive", { n: index }) : t("quiz.break_title", { n: index, left: items.length - index })}
          </h1>
          <p className="mx-auto mt-3 max-w-md leading-relaxed text-muted">{t("quiz.break_body")}</p>
          <div className="mt-8">
            <Breathe />
          </div>
          <div className="mt-8 flex items-center justify-between">
            <Button
              variant="quiet"
              onClick={() => {
                setOnBreak(false);
                setIndex((i) => Math.max(0, i - 1));
              }}
            >
              ← {t("common.back")}
            </Button>
            <span className="hidden text-xs text-muted sm:block">{t("quiz.break_hint")}</span>
            <Button onClick={endBreak}>{t("quiz.break_continue")}</Button>
          </div>
        </div>
      )}

      {!done && !onBreak && !item && loaded && (
        // Shown only if the next question takes a moment (the delay keeps it from flashing on fast answers).
        <p className="animate-rise text-sm text-muted" style={{ animationDelay: "400ms" }}>
          {t("quiz.loading_next")}
        </p>
      )}

      {!done && !onBreak && item && (
        <div key={item.id} className="animate-rise">
          {index === 0 && (
            <p className="mb-6 text-sm text-muted">
              {bundle.questionnaire.instruction} {adaptive && t("quiz.adaptive_note", { total: items.length })}
            </p>
          )}
          <h1 className="min-h-[6.5rem] font-serif text-2xl leading-snug sm:text-[28px]">{item.text}</h1>
          <div className="mt-8 grid gap-2.5" role="radiogroup" aria-label={item.text}>
            {scale.map((s) => {
              const on = answers[item.id] === s.value;
              return (
                <button
                  key={s.value}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => choose(s.value)}
                  className={`flex items-center gap-4 rounded-2xl border px-5 py-4 text-left transition duration-200 ${on ? "border-accent bg-accent/10" : "border-line bg-surface hover:border-ink/25"}`}
                >
                  <span
                    className={`grid size-7 shrink-0 place-items-center rounded-full border text-xs ${on ? "border-accent bg-accent text-white" : "border-line text-muted"}`}
                  >
                    {s.value}
                  </span>
                  <span>{s.label}</span>
                </button>
              );
            })}
          </div>
          <div className="mt-8 flex items-center justify-between">
            <Button variant="quiet" onClick={() => setIndex((i) => Math.max(0, i - 1))} disabled={index === 0}>
              ← {t("common.back")}
            </Button>
            <span className="hidden text-xs text-muted sm:block">{t("quiz.keyboard_hint")}</span>
          </div>
        </div>
      )}

      {done && (
        <div className="animate-rise space-y-10">
          <div>
            <h1 className="font-serif text-3xl">{t("quiz.prefs_title")}</h1>
            <p className="mt-2 text-muted">{t("quiz.prefs_intro")}</p>
          </div>
          <section>
            <h2 className="mb-3 font-medium">{t("quiz.diet_label")}</h2>
            <Chips options={bundle.recommendations.diets} selected={diets} onToggle={toggle(diets, setDiets)} />
          </section>
          <section>
            <h2 className="mb-3 font-medium">{t("quiz.conditions_label")}</h2>
            <Chips options={bundle.recommendations.conditions} selected={conditions} onToggle={toggle(conditions, setConditions)} />
          </section>
          <section>
            <h2 className="mb-3 font-medium">{bundle.safety.wellbeing_check}</h2>
            <div className="flex flex-wrap gap-2">
              {[
                { v: true, label: t("quiz.wellbeing_yes") },
                { v: false, label: t("quiz.wellbeing_no") },
                { v: null, label: t("quiz.wellbeing_skip") },
              ].map((o) => (
                <button
                  key={String(o.v)}
                  type="button"
                  aria-pressed={wellbeing === o.v}
                  onClick={() => setWellbeing(o.v)}
                  className={`rounded-full border px-4 py-2 text-sm transition ${wellbeing === o.v ? "border-primary bg-primary-soft" : "border-line bg-surface text-muted hover:text-ink"}`}
                >
                  {o.label}
                </button>
              ))}
            </div>
          </section>
          {error && <p className="text-sm text-danger">{error}</p>}
          <div className="flex items-center justify-between gap-4">
            <Button
              variant="quiet"
              onClick={() => {
                finishedRef.current = false;
                setOnBreak(false);
                setFinished(false);
                setIndex(seq.length - 1);
              }}
            >
              ← {t("common.back")}
            </Button>
            <Button onClick={submit} disabled={submitting}>
              {submitting ? t("quiz.submitting") : t("quiz.submit")}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
