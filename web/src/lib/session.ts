// Small wrappers around browser storage. Progress stays on the device until the user submits.

export interface Consent { age_confirmed: boolean; accepted: boolean; version: string }
export interface Progress {
  answers: Record<string, number>;
  seconds: Record<string, number>;
  index: number;
  /** Adaptive mode: the items in the order they were asked. */
  order?: string[];
}

const CONSENT_KEY = "manas.consent";
const PROGRESS_KEY = "manas.progress";
const LAST_RESULT_KEY = "manas.lastResult";

function read<T>(storage: Storage, key: string): T | null {
  try {
    const raw = storage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

export const saveConsent = (c: Consent) => sessionStorage.setItem(CONSENT_KEY, JSON.stringify(c));
export const loadConsent = () => read<Consent>(sessionStorage, CONSENT_KEY);

export const saveProgress = (p: Progress) => localStorage.setItem(PROGRESS_KEY, JSON.stringify(p));
export const loadProgress = () => read<Progress>(localStorage, PROGRESS_KEY);
export const clearProgress = () => localStorage.removeItem(PROGRESS_KEY);

export const saveLastResult = (id: string) => localStorage.setItem(LAST_RESULT_KEY, id);
export const clearLastResult = () => localStorage.removeItem(LAST_RESULT_KEY);
