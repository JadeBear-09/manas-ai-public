"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui";
import { useContent } from "@/lib/content";
import { saveConsent } from "@/lib/session";

export default function Begin() {
  const { bundle, t, list } = useContent();
  const router = useRouter();
  const [age, setAge] = useState(false);
  const [accepted, setAccepted] = useState(false);
  if (!bundle) return null;

  const start = () => {
    saveConsent({ age_confirmed: age, accepted, version: bundle.consent_version });
    router.push("/reflect");
  };

  return (
    <div className="mx-auto max-w-lg animate-rise">
      <h1 className="font-serif text-3xl sm:text-4xl">{t("consent.title")}</h1>
      <ul className="mt-8 space-y-4">
        {list("consent.points").map((p) => (
          <li key={p} className="flex gap-3 leading-relaxed">
            <span aria-hidden className="mt-2.5 size-1.5 shrink-0 rounded-full bg-primary" />
            <span>{p}</span>
          </li>
        ))}
      </ul>
      {!bundle.validated && <p className="mt-6 rounded-2xl bg-surface-2 p-4 text-sm text-muted">{bundle.notice}</p>}

      <fieldset className="mt-8 space-y-3">
        {[
          { checked: age, set: setAge, label: t("consent.age_label") },
          { checked: accepted, set: setAccepted, label: t("consent.accept_label") },
        ].map((c) => (
          <label
            key={c.label}
            className="flex cursor-pointer items-start gap-3 rounded-2xl border border-line bg-surface p-4 transition has-[:checked]:border-primary"
          >
            <input
              type="checkbox"
              checked={c.checked}
              onChange={(e) => c.set(e.target.checked)}
              className="mt-0.5 size-5 accent-[var(--primary)]"
            />
            <span>{c.label}</span>
          </label>
        ))}
      </fieldset>

      <Button className="mt-8 w-full" disabled={!(age && accepted)} onClick={start}>
        {t("consent.cta")}
      </Button>
    </div>
  );
}
