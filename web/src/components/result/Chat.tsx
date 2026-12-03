"use client";

import { useRef, useState, type FormEvent } from "react";
import { api, type Answer, type ChatMode, type ChatTurn } from "@/lib/api";
import { useContent } from "@/lib/content";
import { useShell } from "../Shell";
import { HelplineList } from "../SupportDialog";
import { CitedText, SourceChip } from "./parts";

interface Turn { q: string; a?: Answer; failed?: boolean }

/** The earlier turns AyurParam should see: answered ones, minus safety messages and off-topic notes. */
const threadOf = (turns: Turn[]): ChatTurn[] =>
  turns
    .filter((x) => x.a && x.a.source !== "safety" && !x.a.notes.includes("off_topic"))
    .map((x) => ({ q: x.q, a: x.a!.text }));

export function Chat({ assessmentId }: { assessmentId: string }) {
  const { bundle, lang, t, list } = useContent();
  const { openPassage } = useShell();
  // Each mode keeps its own conversation, so a general answer never sits under a question about the result.
  const [mode, setMode] = useState<ChatMode>("result");
  const [history, setHistory] = useState<Record<ChatMode, Turn[]>>({ result: [], general: [] });
  const turns = history[mode];
  const general = mode === "general";
  // After this many questions the thread is closed and the person starts a new chat.
  const cap = bundle?.chat_thread_questions ?? 5;
  const full = turns.length >= cap;
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  const ask = async (q: string) => {
    const text = q.trim();
    if (text.length < 2 || busy || full) return;
    setQuestion("");
    setBusy(true);
    const asked = mode;
    const thread = threadOf(history[asked]);
    const update = (fn: (ts: Turn[]) => Turn[]) => setHistory((h) => ({ ...h, [asked]: fn(h[asked]) }));
    update((ts) => [...ts, { q: text }]);
    try {
      const a = await api.chat(assessmentId, text, lang, asked, thread);
      update((ts) => ts.map((x, i) => (i === ts.length - 1 ? { ...x, a } : x)));
    } catch {
      update((ts) => ts.map((x, i) => (i === ts.length - 1 ? { ...x, failed: true } : x)));
    } finally {
      setBusy(false);
      requestAnimationFrame(() => endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }));
    }
  };

  const newChat = () => {
    setHistory((h) => ({ ...h, [mode]: [] }));
    setQuestion("");
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void ask(question);
  };

  return (
    <section className="mx-auto max-w-2xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-serif text-2xl">{t(general ? "chat.title_general" : "chat.title")}</h2>
        <div role="radiogroup" aria-label={t("chat.mode_label")} className="flex gap-1 rounded-full border border-line bg-surface p-1">
          {(["result", "general"] as const).map((m) => (
            <button
              key={m}
              type="button"
              role="radio"
              aria-checked={mode === m}
              disabled={busy}
              onClick={() => setMode(m)}
              className={`rounded-full px-4 py-1.5 text-sm font-medium transition disabled:opacity-60 ${mode === m ? "bg-primary text-primary-ink" : "text-muted hover:text-ink"}`}
            >
              {t(m === "general" ? "chat.mode_general" : "chat.mode_result")}
            </button>
          ))}
        </div>
      </div>
      <p className="mt-2 text-sm text-muted">
        {general
          ? t(bundle?.llm_enabled ? "chat.intro_general" : "chat.intro_general_template")
          : t(bundle?.llm_enabled ? "chat.intro" : "chat.intro_template")}
      </p>

      <div className="mt-6 space-y-6">
        {turns.map((turn, i) => (
          <div key={i} className="space-y-3">
            <p className="ml-auto w-fit max-w-[85%] rounded-3xl rounded-br-md bg-primary px-4 py-2.5 text-primary-ink">
              {turn.q}
            </p>
            <div className="max-w-[92%] rounded-3xl rounded-bl-md border border-line bg-surface px-5 py-4">
              {!turn.a && !turn.failed && <p className="animate-pulse text-sm text-muted">{t("chat.thinking")}</p>}
              {turn.failed && <p className="text-sm text-muted">{t("common.error")}</p>}
              {turn.a && (
                <>
                  <CitedText text={turn.a.text} />
                  {turn.a.source === "safety" && (
                    <div className="mt-4">
                      <HelplineList />
                    </div>
                  )}
                  {turn.a.source !== "safety" && turn.a.passages.length > 0 && (
                    <p className="mt-3 text-xs text-muted">
                      {t("chat.context_label")}:{" "}
                      {turn.a.passages.map((p) => (
                        <SourceChip key={p} id={p} onClick={() => openPassage(p)} />
                      ))}
                    </p>
                  )}
                </>
              )}
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>

      {full && !busy && (
        <p className="mt-6 text-sm text-muted">{t("chat.thread_full", { n: cap })}</p>
      )}
      {turns.length > 0 && !busy && (
        <button
          type="button"
          onClick={newChat}
          className={`mt-4 rounded-full border border-line px-4 py-2 text-sm font-medium transition ${full ? "bg-primary text-primary-ink" : "bg-surface text-muted hover:text-ink"}`}
        >
          {t("chat.new_chat")}
        </button>
      )}

      {turns.length === 0 && (
        <div className="mt-6 flex flex-wrap gap-2">
          {list(general ? "chat.suggestions_general" : "chat.suggestions").map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => void ask(s)}
              className="rounded-full border border-line bg-surface px-4 py-2 text-sm text-muted transition hover:text-ink"
            >
              {s}
            </button>
          ))}
        </div>
      )}

      <form onSubmit={onSubmit} className="sticky bottom-4 mt-8 flex gap-2 rounded-full border border-line bg-surface p-1.5 shadow-lg">
        <label htmlFor="ask" className="sr-only">
          {t("chat.title")}
        </label>
        <input
          id="ask"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={t(general ? "chat.placeholder_general" : "chat.placeholder")}
          maxLength={1000}
          disabled={full}
          className="min-w-0 flex-1 bg-transparent px-4 outline-none placeholder:text-muted"
        />
        <button
          type="submit"
          disabled={busy || full || question.trim().length < 2}
          className="rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-ink disabled:opacity-40"
        >
          {t("chat.send")}
        </button>
      </form>
    </section>
  );
}
