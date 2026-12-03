"use client";

import { useEffect, useState } from "react";
import { api, type Answer } from "@/lib/api";
import { useContent } from "@/lib/content";
import { useShell } from "../Shell";
import { CitedText, SourceChip } from "./parts";

export function Explanation({ assessmentId }: { assessmentId: string }) {
  const { bundle, lang, t } = useContent();
  const { openPassage } = useShell();
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setAnswer(null);
    setFailed(false);
    api
      .explanation(assessmentId, lang)
      .then((a) => !cancelled && setAnswer(a))
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
    };
  }, [assessmentId, lang]);

  return (
    <section className="rounded-3xl border border-line bg-surface p-5 sm:p-7">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-serif text-xl">{t("result.explanation_title")}</h2>
        {answer && (
          <span className="rounded-full bg-primary-soft px-3 py-1 text-xs font-medium text-primary">
            {answer.source === "model" ? t("result.source_model") : t("result.source_template")}
          </span>
        )}
      </div>
      {!answer && !failed && (
        <div className="space-y-2" aria-busy="true">
          {bundle?.llm_enabled && <p className="mb-3 text-sm text-muted">{t("result.explaining")}</p>}
          {[90, 100, 75].map((w) => (
            <div key={w} className="h-3.5 animate-pulse rounded-full bg-surface-2" style={{ width: `${w}%` }} />
          ))}
        </div>
      )}
      {failed && <p className="text-muted">{t("common.error")}</p>}
      {answer && <CitedText text={answer.text} />}
      {answer && answer.citations.length === 0 && answer.passages.length > 0 && (
        <p className="mt-4 text-xs text-muted">
          {t("result.based_on")}:{" "}
          {answer.passages.map((p) => (
            <SourceChip key={p} id={p} onClick={() => openPassage(p)} />
          ))}
        </p>
      )}
    </section>
  );
}
