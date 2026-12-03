import { afterEach, describe, expect, it, vi } from "vitest";
import { requestJson } from "@/shared/api/http";

const feedback = { messages: { denied: "Отказано" }, offline: "Нет связи", fallback: (status: number) => `Ошибка ${status}` };
afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "vg_csrf=; Max-Age=0; path=/";
});
describe("shared same-origin JSON transport", () => {
  it("accepts a 204 without parsing a nonexistent JSON body", async () => {
    const json = vi.fn();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 204, json }));
    expect(await requestJson<void>("/api/logout", { method: "POST" }, feedback)).toEqual({ ok: true, data: undefined });
    expect(json).not.toHaveBeenCalled();
  });
  it("accepts Headers objects, preserves content type, and never lets callers replace CSRF", async () => {
    document.cookie = "vg_csrf=correct-token; path=/";
    const fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({}) });
    vi.stubGlobal("fetch", fetch);
    await requestJson("/api/test", { method: "POST", headers: new Headers({ "Content-Type": "application/json", "X-CSRF-Token": "wrong-token" }) }, feedback);
    const headers = new Headers(fetch.mock.calls[0]?.[1].headers);
    expect(headers.get("content-type")).toBe("application/json");
    expect(headers.get("x-csrf-token")).toBe("correct-token");
  });
  it("does not expose structured validation details as a raw user message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 422, json: async () => ({ detail: [{ secret: "internal" }] }) }));
    expect(await requestJson("/api/test", undefined, feedback)).toEqual({ ok: false, status: 422, code: undefined, message: "Ошибка 422" });
  });
  it("on csrf_failed fetches a fresh CSRF cookie and retries once with it", async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce({ ok: false, status: 403, json: async () => ({ detail: "csrf_failed" }) })
      .mockImplementationOnce(async () => { document.cookie = "vg_csrf=fresh; path=/"; return { ok: true, status: 204 }; })
      .mockResolvedValueOnce({ ok: true, status: 201, json: async () => ({ id: 1 }) });
    vi.stubGlobal("fetch", fetch);
    expect(await requestJson("/api/admin/templates", { method: "POST" }, feedback)).toEqual({ ok: true, data: { id: 1 } });
    expect(fetch.mock.calls[1]?.[0]).toBe("/api/auth/csrf");
    expect(new Headers(fetch.mock.calls[2]?.[1].headers).get("x-csrf-token")).toBe("fresh");
  });
});
