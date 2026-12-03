"use client";

import { useContent } from "@/lib/content";
import { Dialog } from "./Dialog";

export function HelplineList() {
  const { bundle, t } = useContent();
  return (
    <ul className="space-y-3">
      {bundle?.safety.helplines.map((h) => (
        <li key={h.number} className="flex items-center gap-4 rounded-2xl border border-line bg-surface-2/60 p-4">
          <div className="min-w-0 flex-1">
            <p className="font-medium">{h.name}</p>
            <p className="mt-0.5 text-sm text-muted">{h.detail}</p>
          </div>
          <a
            href={`tel:${h.number}`}
            className="shrink-0 rounded-full bg-primary px-4 py-2 text-sm font-medium text-primary-ink"
            aria-label={`${t("support.call")} ${h.number}`}
          >
            {h.number}
          </a>
        </li>
      ))}
    </ul>
  );
}

export function SupportDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useContent();
  return (
    <Dialog open={open} onClose={onClose} title={t("support.title")} closeLabel={t("common.close")}>
      <p className="mb-5 text-muted">{t("support.body")}</p>
      <HelplineList />
    </Dialog>
  );
}
