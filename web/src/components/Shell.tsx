"use client";

import Link from "next/link";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { useContent } from "@/lib/content";
import { LotusMark } from "./Chakra";
import { PassageSheet } from "./PassageSheet";
import { SupportDialog } from "./SupportDialog";

interface ShellActions {
  openSupport: () => void;
  openPassage: (id: string) => void;
}

const ActionsCtx = createContext<ShellActions>({ openSupport: () => {}, openPassage: () => {} });
export const useShell = () => useContext(ActionsCtx);

function ThemeToggle({ label }: { label: string }) {
  const toggle = () => {
    const dark = !document.documentElement.classList.contains("dark");
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("manas.theme", dark ? "dark" : "light");
  };
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      title={label}
      className="grid size-9 place-items-center rounded-full text-muted transition hover:bg-surface-2 hover:text-ink"
    >
      <svg viewBox="0 0 24 24" className="size-[18px]" fill="none" stroke="currentColor" strokeWidth="1.6">
        <path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5Z" strokeLinejoin="round" />
      </svg>
    </button>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { bundle, lang, setLang, t, error } = useContent();
  const [supportOpen, setSupportOpen] = useState(false);
  const [passageId, setPassageId] = useState<string | null>(null);

  const openSupport = useCallback(() => setSupportOpen(true), []);
  const openPassage = useCallback((id: string) => setPassageId(id), []);

  const otherLang = bundle?.languages.find((l) => l !== lang);

  return (
    <ActionsCtx.Provider value={{ openSupport, openPassage }}>
      <div className="relative z-[1] flex min-h-dvh flex-col">
        <header className="sticky top-0 z-30 border-b border-line/70 bg-bg/85 backdrop-blur">
          <div className="mx-auto flex h-14 max-w-5xl items-center gap-2 px-4 sm:gap-3 sm:px-6">
            <Link href="/" className="flex shrink-0 items-center gap-1.5 whitespace-nowrap font-serif text-base tracking-tight sm:gap-2 sm:text-lg">
              <LotusMark size={22} className="size-[18px] text-primary sm:size-[22px]" />
              {t("common.app_name") || "MANAS-AI"}
            </Link>
            {bundle && !bundle.validated && (
              <span className="whitespace-nowrap rounded-full border border-accent/40 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-accent sm:px-2 sm:text-[11px]">
                {t("common.prototype_badge")}
              </span>
            )}
            <div className="ml-auto flex items-center sm:gap-1">
              <button
                type="button"
                onClick={openSupport}
                className="whitespace-nowrap rounded-full px-2 py-1.5 text-sm text-muted transition hover:bg-surface-2 hover:text-ink sm:px-3"
              >
                {/* Help stays one tap away on every screen size; phones get the short label. */}
                <span className="sm:hidden">{t("common.help_short")}</span>
                <span className="hidden sm:inline">{t("common.help_link")}</span>
              </button>
              {otherLang && (
                <button
                  type="button"
                  onClick={() => setLang(otherLang)}
                  className="whitespace-nowrap rounded-full px-2 py-1.5 text-sm font-medium text-ink transition hover:bg-surface-2 sm:px-3"
                >
                  {t("common.switch_language")}
                </button>
              )}
              <ThemeToggle label={t("common.theme_toggle")} />
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-5xl flex-1 px-4 pb-16 pt-6 sm:px-6 sm:pt-10">
          {error ? (
            <p className="mt-20 text-center text-muted">{error}</p>
          ) : bundle ? (
            children
          ) : (
            <div className="mt-24 flex justify-center" aria-busy="true">
              <LotusMark size={36} className="animate-pulse text-primary" />
            </div>
          )}
        </main>

        <footer className="border-t border-line/70">
          <div className="mx-auto flex max-w-5xl flex-col gap-2 px-4 py-6 text-xs text-muted sm:flex-row sm:items-center sm:justify-between sm:px-6">
            <p className="max-w-xl">{bundle?.safety.disclaimer}</p>
            <div className="flex items-center gap-4">
              <button type="button" onClick={openSupport} className="underline-offset-4 hover:underline sm:hidden">
                {t("common.help_link")}
              </button>
              <span>{t("footer.made_for")}</span>
            </div>
          </div>
        </footer>
      </div>

      <SupportDialog open={supportOpen} onClose={() => setSupportOpen(false)} />
      <PassageSheet id={passageId} onClose={() => setPassageId(null)} />
    </ActionsCtx.Provider>
  );
}
