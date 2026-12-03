"use client";

import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Chat } from "@/components/result/Chat";
import { Explanation } from "@/components/result/Explanation";
import { Breathe, GunaBars, Portrait, SourceChip, WhyResult } from "@/components/result/parts";
import { PlanView, SuggestionsGlance } from "@/components/result/PlanView";
import { ShareButton } from "@/components/result/ShareCard";
import { useShell } from "@/components/Shell";
import { HelplineList } from "@/components/SupportDialog";
import { Dialog } from "@/components/Dialog";
import { Button, LinkButton, gunaText } from "@/components/ui";
import { api, ApiError, type Assessment } from "@/lib/api";
import { useContent } from "@/lib/content";
import { clearLastResult } from "@/lib/session";

type Tab = "overview" | "plan" | "ask";

function ResultView() {
  const { id } = useParams<{ id: string }>();
  const search = useSearchParams();
  const router = useRouter();
  const { bundle, t } = useContent();
  const { openPassage } = useShell();
  const [data, setData] = useState<Assessment | null>(null);
  const [missing, setMissing] = useState(false);
  const [tab, setTab] = useState<Tab>("overview");
  const [supportOpen, setSupportOpen] = useState(search.get("support") === "1");

  useEffect(() => {
    api
      .assessment(id)
      .then(setData)
      .catch((e) => setMissing(e instanceof ApiError && e.status === 404));
  }, [id]);

  if (!bundle) return null;
  if (missing) {
    return (
      <div className="mx-auto mt-16 max-w-md text-center">
        <p className="text-muted">{t("result.deleted")}</p>
        <LinkButton href="/" className="mt-6">
          {t("common.start")}
        </LinkButton>
      </div>
    );
  }
  if (!data) return null;

  const { result, plan } = data;
  const cls = result.classification;
  const types = cls.types.map((tid) => ({ id: tid, ...bundle.types[tid] }));
  const names = types.map((x) => x.name).join(" / ");
  const qualityKey = result.quality.flags[0];

  const remove = async () => {
    if (!window.confirm(t("result.delete_confirm"))) return;
    await api.deleteAssessment(id);
    clearLastResult();
    router.replace("/");
  };

  const tabs: { id: Tab; label: string }[] = [
    { id: "overview", label: t("result.tabs_overview") },
    { id: "plan", label: t("result.tabs_plan") },
    { id: "ask", label: t("result.tabs_ask") },
  ];

  return (
    <div className="animate-rise">
      <header className="mx-auto max-w-3xl text-center">
        <p className="text-sm font-medium tracking-wide text-accent">{t("result.title")}</p>
        {types.length > 0 ? (
          <>
            <h1 className="mt-5 flex flex-wrap items-baseline justify-center gap-x-4 gap-y-1">
              {types.map((x) => (
                <span key={x.id} className="flex flex-col items-center">
                  <span lang="sa" className={`font-sanskrit text-6xl sm:text-7xl ${gunaText[x.guna] ?? ""}`}>
                    {x.sanskrit}
                  </span>
                  <span className="mt-1 font-serif text-2xl">{x.name_en}</span>
                </span>
              ))}
            </h1>
            <p className="mx-auto mt-6 max-w-xl text-lg leading-relaxed">{t(`result.headline_${cls.kind}`, { types: names })}</p>
            {types.map((x) => (
              <p key={x.id} className="mx-auto mt-3 max-w-xl leading-relaxed text-muted">
                {x.summary} <SourceChip id={x.classical_ref} onClick={() => openPassage(x.classical_ref)} />
              </p>
            ))}
          </>
        ) : (
          <>
            <h1 className="mt-5 font-serif text-3xl sm:text-4xl">{t("result.headline_unclear")}</h1>
            <p className="mx-auto mt-4 max-w-xl leading-relaxed text-muted">
              {qualityKey ? t(`result.quality_${qualityKey}`) : t("result.unclear_body")}
            </p>
          </>
        )}
        {bundle.questionnaire.adaptive && result.quality.answered_ratio < 1 && (
          <p className="mx-auto mt-6 max-w-md text-xs text-muted">
            {t("result.based_on_count", {
              n: Math.round(result.quality.answered_ratio * bundle.questionnaire.items.length),
              total: bundle.questionnaire.items.length,
            })}
          </p>
        )}
        {!bundle.validated && <p className="mx-auto mt-6 max-w-md text-xs text-muted">{bundle.notice}</p>}
      </header>

      <nav className="mx-auto mt-10 flex w-fit gap-1 rounded-full border border-line bg-surface p-1" aria-label={t("result.title")}>
        {tabs.map((x) => (
          <button
            key={x.id}
            type="button"
            onClick={() => setTab(x.id)}
            aria-current={tab === x.id ? "page" : undefined}
            className={`rounded-full px-5 py-2 text-sm font-medium transition ${tab === x.id ? "bg-primary text-primary-ink" : "text-muted hover:text-ink"}`}
          >
            {x.label}
          </button>
        ))}
      </nav>

      <div className="mx-auto mt-10 max-w-4xl">
        {tab === "overview" && (
          <div className="grid gap-6 lg:grid-cols-[1fr_1.35fr]">
            <div className="space-y-6">
              <Portrait keys={data.portrait} />
              <section className="rounded-3xl border border-line bg-surface p-5 sm:p-7">
                <h2 className="mb-5 font-serif text-xl">{t("result.balance_title")}</h2>
                <GunaBars result={result} />
              </section>
              <SuggestionsGlance
                plan={plan}
                onOpenPlan={() => {
                  setTab("plan");
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
              />
              <Breathe />
            </div>
            <div className="space-y-6">
              <Explanation assessmentId={id} />
              <WhyResult result={result} />
              <div className="flex flex-wrap items-center gap-3">
                <ShareButton result={result} />
                <LinkButton href="/begin" variant="outline" className="px-5 py-2.5 text-sm">
                  {t("result.retake")}
                </LinkButton>
                <Button variant="quiet" className="px-4 py-2.5 text-sm text-danger" onClick={() => void remove()}>
                  {t("result.delete")}
                </Button>
              </div>
            </div>
          </div>
        )}
        {tab === "plan" && <PlanView plan={plan} />}
        {tab === "ask" && <Chat assessmentId={id} />}
      </div>

      <Dialog open={supportOpen} onClose={() => setSupportOpen(false)} title={t("support.title")} closeLabel={t("common.close")}>
        <p className="mb-5 text-muted">{bundle.safety.distress_message}</p>
        <HelplineList />
        <Button className="mt-6 w-full" onClick={() => setSupportOpen(false)}>
          {t("support.continue_to_result")}
        </Button>
      </Dialog>
    </div>
  );
}

export default function ResultPage() {
  return (
    <Suspense>
      <ResultView />
    </Suspense>
  );
}
