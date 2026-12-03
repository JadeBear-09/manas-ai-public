"use client";

import type { Plan } from "@/lib/api";
import { useContent } from "@/lib/content";
import { useShell } from "../Shell";
import { SourceChip } from "./parts";

function Practice({ id, badge, showCategory = true }: { id: string; badge?: string; showCategory?: boolean }) {
  const { bundle, t } = useContent();
  const { openPassage } = useShell();
  const rec = bundle?.recommendations.library[id];
  if (!rec) return null;
  return (
    <article className="rounded-2xl border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center gap-2">
        {showCategory && (
          <span className="text-[11px] font-medium uppercase tracking-wider text-muted">
            {bundle?.recommendations.categories[rec.category]}
          </span>
        )}
        {badge && (
          <span className="rounded-full bg-accent/15 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-accent">
            {badge}
          </span>
        )}
      </div>
      <h3 className="mt-1.5 font-serif text-lg">{rec.title}</h3>
      <p className="mt-1.5 leading-relaxed text-ink/90">{rec.text}</p>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-primary">{t("plan.why")}</summary>
        <p className="mt-2 leading-relaxed text-muted">
          {rec.why}{" "}
          {rec.sources.map((s) => (
            <SourceChip key={s} id={s} onClick={() => openPassage(s)} />
          ))}
        </p>
      </details>
    </article>
  );
}

export function PlanView({ plan }: { plan: Plan }) {
  const { bundle, t } = useContent();
  if (!bundle) return null;
  return (
    <div className="space-y-12">
      <section>
        <h2 className="font-serif text-2xl">{t("plan.title")}</h2>
        <p className="mt-2 max-w-xl text-muted">{t("plan.intro")}</p>
        <ol className="mt-6 space-y-4">
          {plan.days.map((id, i) => (
            <li key={id} className="grid gap-3 sm:grid-cols-[5.5rem_1fr]">
              <span className="pt-1 font-serif text-lg text-accent">{t("plan.day", { n: i + 1 })}</span>
              <Practice id={id} badge={t("plan.new_today")} />
            </li>
          ))}
        </ol>
      </section>

      <section>
        <h2 className="font-serif text-2xl">{t("plan.by_category")}</h2>
        {plan.excluded.length > 0 && <p className="mt-2 text-sm text-muted">{t("plan.excluded_note")}</p>}
        <div className="mt-6 space-y-8">
          {Object.entries(plan.by_category).map(([cat, ids]) => (
            <div key={cat}>
              <h3 className="mb-3 text-sm font-medium uppercase tracking-wider text-muted">
                {bundle.recommendations.categories[cat]}
              </h3>
              <div className="grid gap-3 sm:grid-cols-2">
                {ids.map((id) => (
                  <Practice key={id} id={id} showCategory={false} />
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

/** Overview card: the first practice in each category, so food, yoga, mudra and routine are visible without opening the plan tab. */
export function SuggestionsGlance({ plan, onOpenPlan }: { plan: Plan; onOpenPlan: () => void }) {
  const { bundle, t } = useContent();
  if (!bundle) return null;
  // Category order comes from content (food, routine, yoga, mudra, conduct, clarity), not plan priority.
  const rows = Object.keys(bundle.recommendations.categories)
    .map((cat) => ({ cat, id: plan.by_category[cat]?.[0] }))
    .map(({ cat, id }) => ({ cat, rec: id ? bundle.recommendations.library[id] : undefined }))
    .filter((r) => r.rec);
  if (rows.length === 0) return null;
  return (
    <section className="rounded-3xl border border-line bg-surface p-5 sm:p-7">
      <h2 className="font-serif text-xl">{t("result.suggestions_title")}</h2>
      <p className="mt-1.5 text-sm text-muted">{t("result.suggestions_intro")}</p>
      <ul className="mt-5 divide-y divide-line">
        {rows.map(({ cat, rec }) => (
          <li key={cat} className="py-3 first:pt-0 last:pb-0">
            <p className="text-[11px] font-medium uppercase tracking-wider text-muted">{bundle.recommendations.categories[cat]}</p>
            <p className="mt-0.5 font-serif text-lg">{rec!.title}</p>
            <p className="mt-0.5 text-sm leading-relaxed text-ink/85">{rec!.text}</p>
          </li>
        ))}
      </ul>
      <button
        type="button"
        onClick={onOpenPlan}
        className="mt-5 w-full rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-ink transition hover:opacity-90"
      >
        {t("result.suggestions_more")} →
      </button>
    </section>
  );
}
