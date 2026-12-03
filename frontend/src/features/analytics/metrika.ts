/** Яндекс Метрика: номер счётчика задаётся при сборке (VG_YM_ID), пусто — выключена. */
export const YM_ID = process.env.NEXT_PUBLIC_YM_ID ?? "";
export const CONSENT_KEY = "vg_analytics";
/** Срок хранения ответа на плашку cookie: один год. */
export const CONSENT_MAX_AGE = 365 * 24 * 60 * 60;

export type Consent = "yes" | "no" | null;

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const encoded = encodeURIComponent(name);
  for (const part of document.cookie.split(";")) {
    const [rawKey, ...rest] = part.trim().split("=");
    if (rawKey === encoded || rawKey === name) {
      return decodeURIComponent(rest.join("="));
    }
  }
  return null;
}

function parseConsent(v: string | null): Consent {
  return v === "yes" || v === "no" ? v : null;
}

export function readConsent(): Consent {
  try {
    const fromCookie = parseConsent(readCookie(CONSENT_KEY));
    if (fromCookie) return fromCookie;
    const fromStorage = parseConsent(localStorage.getItem(CONSENT_KEY));
    if (fromStorage) {
      saveConsent(fromStorage);
      return fromStorage;
    }
    return null;
  } catch {
    return null;
  }
}

export function saveConsent(v: "yes" | "no"): void {
  try {
    const secure = location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `${CONSENT_KEY}=${encodeURIComponent(v)}; Path=/; Max-Age=${CONSENT_MAX_AGE}; SameSite=Lax${secure}`;
    localStorage.setItem(CONSENT_KEY, v);
  } catch {
    // приватный режим: просто не запомним
  }
}

type Ym = ((id: number, method: string, ...args: unknown[]) => void) & {
  a?: unknown[];
  l?: number;
};

export function loadMetrika(id: string): void {
  const w = window as unknown as { ym?: Ym };
  if (!id || w.ym) return;
  const ym: Ym = (...args: unknown[]) => {
    (ym.a = ym.a ?? []).push(args);
  };
  ym.l = Date.now();
  w.ym = ym;
  const s = document.createElement("script");
  s.async = true;
  s.src = "https://mc.yandex.ru/metrika/tag.js";
  document.head.appendChild(s);
  ym(Number(id), "init", {
    clickmap: true,
    trackLinks: true,
    accurateTrackBounce: true,
    webvisor: false,
  });
}
