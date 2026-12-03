import { csrfHeaders } from "@/shared/api/csrf";
export type ApiResult<T> = { ok: true; data: T } | { ok: false; message: string; code?: string; status?: number };
export type Feedback = {
  messages: Record<string, string>;
  offline: string;
  fallback: (status: number, code?: string) => string;
};
/** Same-origin JSON API only. S3 signed uploads deliberately do not use this transport. */
export async function requestJson<T>(url: string, init: RequestInit | undefined, feedback: Feedback): Promise<ApiResult<T>> {
  const first = await send<T>(url, init, feedback);
  // Пропавшую CSRF-cookie (например, после выхода покупателя в той же вкладке) сервер выдаёт заново: повторяем один раз.
  if (!first.ok && first.code === "csrf_failed") {
    try { await fetch("/api/auth/csrf", { credentials: "same-origin" }); } catch { return first; }
    return send<T>(url, init, feedback);
  }
  return first;
}

async function send<T>(url: string, init: RequestInit | undefined, feedback: Feedback): Promise<ApiResult<T>> {
  const headers = Object.fromEntries(new Headers(init?.headers).entries());
  if (init?.method && !["GET", "HEAD", "OPTIONS"].includes(init.method.toUpperCase())) {
    for (const [name, value] of Object.entries(csrfHeaders())) {
      for (const existing of Object.keys(headers)) {
        if (existing.toLowerCase() === name.toLowerCase()) delete headers[existing];
      }
      headers[name] = value;
    }
  }
  try {
    const res = await fetch(url, { credentials: "same-origin", ...init, headers });
    if (res.ok) return { ok: true, data: res.status === 204 ? undefined as T : await res.json() as T };
    let detail: unknown;
    try { detail = ((await res.json()) as { detail?: unknown }).detail; } catch { detail = undefined; }
    const code = typeof detail === "string" ? detail : undefined;
    return { ok: false, status: res.status, code, message: (code && feedback.messages[code]) || feedback.fallback(res.status, code) };
  } catch {
    return { ok: false, message: feedback.offline };
  }
}
export const jsonBody = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body), headers: { "Content-Type": "application/json" } });
