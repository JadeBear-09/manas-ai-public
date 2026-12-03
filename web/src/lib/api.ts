// Typed client for the MANAS-AI API. Requests go to /api/*, which next.config.ts proxies to the
// FastAPI service, so the browser only ever talks to one origin.

export type Lang = string;

export interface ScaleOption { value: number; label: string }
export interface QuestionItem { id: string; domain: string; domain_name: string; text: string }
export interface Helpline { name: string; number: string; detail: string; url: string | null }
export interface TypeInfo {
  guna: string; name: string; name_en: string; sanskrit: string; iast: string;
  summary: string; classical_ref: string;
}
export interface RecInfo { category: string; title: string; text: string; why: string; sources: string[] }
export interface Option { id: string; label: string }

export interface ContentBundle {
  content_version: string;
  language: Lang;
  languages: Lang[];
  validated: boolean;
  llm_enabled: boolean;
  /** Questions in one Ask thread before the person starts a new chat. */
  chat_thread_questions: number;
  notice: string;
  ui: Record<string, unknown>;
  questionnaire: { instruction: string; break_every: number; adaptive: boolean; scale: ScaleOption[]; items: QuestionItem[] };
  gunas: { id: string; name: string; gist: string }[];
  facets: Record<string, string>;
  domains: Record<string, string>;
  types: Record<string, TypeInfo>;
  portrait: {
    lead: Record<string, string>;
    co_dominant: string;
    all_balanced: string;
    strengths_two: string;
    strengths_one: string;
    strengths_none: string;
    growth_one: string;
    growth_none: string;
    strengths: Record<string, string>;
    growth: Record<string, string>;
  };
  recommendations: {
    categories: Record<string, string>;
    diets: Option[];
    conditions: Option[];
    library: Record<string, RecInfo>;
  };
  safety: { disclaimer: string; helplines: Helpline[]; wellbeing_check: string; distress_message: string };
  consent_version: string;
}

export interface GunaScore { guna: string; score: number; share: number; percent: number }
export interface TypeMatch { type_id: string; guna: string; similarity: number }
export interface TraceItem { item_id: string; answer: number; contribution: number }
export interface AssessmentResult {
  content_version: string;
  gunas: GunaScore[];
  dominant_gunas: string[];
  domains: Record<string, Record<string, number>>;
  facets: Record<string, number>;
  matches: TypeMatch[];
  classification: { kind: "clear" | "leaning" | "mixed" | "unclear"; types: string[]; margin: number; reason: string };
  quality: { answered_ratio: number; same_answer_ratio: number; median_seconds: number | null; inconsistent_pairs: [string, string][]; flags: string[] };
  trace: Record<string, TraceItem[]>;
}
export interface Plan {
  selected: { id: string; category: string; priority: number; because: string[] }[];
  by_category: Record<string, string[]>;
  days: string[];
  excluded: { id: string; reason: string }[];
}
export interface PortraitKeys { lead: string[]; strengths: string[]; growth: string[] }
export interface Assessment {
  id: string; language: Lang; result: AssessmentResult; plan: Plan; portrait: PortraitKeys | null; show_support: boolean;
}
export type ChatMode = "result" | "general";
export interface ChatTurn { q: string; a: string }
export interface Answer { text: string; citations: string[]; passages: string[]; source: "model" | "template" | "safety"; notes: string[] }
export interface Passage {
  id: string; text_name: string; section: string; chapter: string; verse: string;
  sanskrit: string; transliteration: string; translation: Record<string, string>;
  translation_source: string; sanskrit_source: string; edition: string; commentary: string | null;
  license: string; verification_status: "unverified" | "verified"; verified_by: string | null; tags: string[];
}

export interface AssessmentInput {
  answers: Record<string, number>;
  seconds?: Record<string, number>;
  language: Lang;
  consent: { age_confirmed: boolean; accepted: boolean; version: string };
  preferences: { diets: string[]; conditions: string[] };
  wellbeing_low: boolean | null;
}

export interface AdaptiveStep { next_item: string | null; done: boolean; confidence: number; progress: number; asked: number; reason: string }

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* body was not JSON */
    }
    throw new ApiError(res.status, String(detail));
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export const api = {
  content: (lang: Lang) => request<ContentBundle>(`/api/content?lang=${encodeURIComponent(lang)}`),
  createAssessment: (body: AssessmentInput) =>
    request<Assessment>("/api/assessments", { method: "POST", body: JSON.stringify(body) }),
  assessment: (id: string) => request<Assessment>(`/api/assessments/${encodeURIComponent(id)}`),
  deleteAssessment: (id: string) =>
    request<void>(`/api/assessments/${encodeURIComponent(id)}`, { method: "DELETE" }),
  explanation: (id: string, language: Lang) =>
    request<Answer>(`/api/assessments/${encodeURIComponent(id)}/explanation`, {
      method: "POST",
      body: JSON.stringify({ language }),
    }),
  /** ``general`` asks AyurParam about Ayurveda in general; the person's result is not sent. */
  /** ``history`` is the earlier turns of this Ask thread, oldest first, so a follow-up keeps the topic. */
  chat: (id: string, question: string, language: Lang, mode: ChatMode = "result", history: ChatTurn[] = []) =>
    request<Answer>(`/api/assessments/${encodeURIComponent(id)}/chat`, {
      method: "POST",
      body: JSON.stringify({ question, language, mode, history }),
    }),
  passage: (id: string) => request<Passage>(`/api/passages/${encodeURIComponent(id)}`),
  nextQuestion: (answers: Record<string, number>, order: string[]) =>
    request<AdaptiveStep>("/api/questionnaire/next", { method: "POST", body: JSON.stringify({ answers, order }) }),
  /** Start AyurParam's GPU ahead of a result. Best effort: failures are ignored. */
  warmModel: () => request<{ status: string }>("/api/model/warm", { method: "POST" }).catch(() => undefined),
};
