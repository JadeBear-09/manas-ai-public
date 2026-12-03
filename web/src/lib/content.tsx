"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type ContentBundle, type Lang } from "./api";

// All copy, questions and options come from the API (content/ in the repo). The web app has no
// strings of its own apart from this fallback shown if the API cannot be reached at all.
const OFFLINE_MESSAGE = "MANAS-AI could not reach its server. Please refresh in a moment.";
const LANG_KEY = "manas.lang";

interface ContentState {
  bundle: ContentBundle | null;
  lang: Lang;
  setLang: (lang: Lang) => void;
  error: string | null;
  t: (key: string, vars?: Record<string, string | number>) => string;
  list: (key: string) => string[];
}

const Ctx = createContext<ContentState | null>(null);

function lookup(tree: unknown, key: string): unknown {
  return key.split(".").reduce<unknown>(
    (node, part) => (node && typeof node === "object" ? (node as Record<string, unknown>)[part] : undefined),
    tree,
  );
}

export function fill(template: string, vars?: Record<string, string | number>): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m));
}

export function ContentProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");
  const [bundle, setBundle] = useState<ContentBundle | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const saved = window.localStorage.getItem(LANG_KEY);
    if (saved) setLangState(saved);
  }, []);

  useEffect(() => {
    let cancelled = false;
    api
      .content(lang)
      .then((b) => {
        if (cancelled) return;
        setBundle(b);
        setError(null);
        document.documentElement.lang = b.language;
      })
      .catch(() => !cancelled && setError(OFFLINE_MESSAGE));
    return () => {
      cancelled = true;
    };
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    window.localStorage.setItem(LANG_KEY, next);
    setLangState(next);
  }, []);

  const t = useCallback(
    (key: string, vars?: Record<string, string | number>) => {
      const v = lookup(bundle?.ui, key);
      return typeof v === "string" ? fill(v, vars) : "";
    },
    [bundle],
  );

  const list = useCallback(
    (key: string) => {
      const v = lookup(bundle?.ui, key);
      return Array.isArray(v) ? v.map(String) : [];
    },
    [bundle],
  );

  const value = useMemo(() => ({ bundle, lang, setLang, error, t, list }), [bundle, lang, setLang, error, t, list]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useContent(): ContentState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useContent must be used inside <ContentProvider>");
  return ctx;
}
