"use client";

import { useEffect, useState } from "react";
import { api, type Passage } from "@/lib/api";
import { useContent } from "@/lib/content";
import { Dialog } from "./Dialog";

/** Shows one classical passage: Sanskrit, IAST, meaning and full provenance. */
export function PassageSheet({ id, onClose }: { id: string | null; onClose: () => void }) {
  const { lang, t } = useContent();
  const [passage, setPassage] = useState<Passage | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!id) return;
    setPassage(null);
    setFailed(false);
    api.passage(id).then(setPassage).catch(() => setFailed(true));
  }, [id]);

  const title = passage ? `${passage.text_name} · ${passage.section} ${passage.chapter}.${passage.verse}` : "";

  return (
    <Dialog open={!!id} onClose={onClose} title={title || "…"} closeLabel={t("common.close")} wide>
      {failed && <p className="text-muted">{t("common.error")}</p>}
      {passage && (
        <div className="space-y-6">
          <section>
            <h3 className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">{t("passage.sanskrit")}</h3>
            <p lang="sa" className="whitespace-pre-line font-sanskrit text-xl leading-relaxed">
              {passage.sanskrit}
            </p>
          </section>
          <section>
            <h3 className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">
              {t("passage.transliteration")}
            </h3>
            <p lang="sa-Latn" className="whitespace-pre-line font-sanskrit italic leading-relaxed text-ink/85">
              {passage.transliteration}
            </p>
          </section>
          <section>
            <h3 className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">{t("passage.translation")}</h3>
            <p className="leading-relaxed">{passage.translation[lang] ?? passage.translation.en}</p>
          </section>
          <dl className="grid gap-x-6 gap-y-2 rounded-2xl bg-surface-2/70 p-4 text-sm sm:grid-cols-[auto_1fr]">
            <dt className="text-muted">{t("passage.source")}</dt>
            <dd>{passage.sanskrit_source}</dd>
            <dt className="text-muted">{t("passage.edition")}</dt>
            <dd>{passage.edition}</dd>
            <dt className="text-muted">{t("passage.translation")}</dt>
            <dd>{passage.translation_source}</dd>
            <dt className="text-muted">{t("passage.license")}</dt>
            <dd>{passage.license}</dd>
            <dt className="sr-only">Status</dt>
            <dd className="sm:col-span-2">
              <span
                className={`inline-flex items-center gap-1.5 text-xs ${passage.verification_status === "verified" ? "text-primary" : "text-accent"}`}
              >
                <span className="size-1.5 rounded-full bg-current" />
                {passage.verification_status === "verified" ? t("passage.verified") : t("passage.unverified")}
              </span>
            </dd>
          </dl>
        </div>
      )}
    </Dialog>
  );
}
