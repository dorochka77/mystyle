import { afterEach, describe, expect, it, vi } from "vitest";
import { logout } from "@/features/auth/auth";
import { adminLogout } from "@/features/admin/admin";
import { generationStatusLabel, orderStatusLabel, paymentStatusLabel } from "@/features/order/status";

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "vg_csrf=; Max-Age=0; path=/";
});
describe("logout and statuses over the contract client", () => {
  it("both logouts send CSRF and preserve their distinct URLs", async () => {
    document.cookie = "vg_csrf=local-test-csrf; path=/";
    const fetch = vi.fn().mockResolvedValue({ ok: true, status: 204 });
    vi.stubGlobal("fetch", fetch);
    expect((await logout()).ok).toBe(true);
    expect((await adminLogout()).ok).toBe(true);
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(["/api/auth/logout", "/api/admin/logout"]);
    for (const [, options] of fetch.mock.calls) {
      expect(options).toMatchObject({ method: "POST", credentials: "same-origin", headers: { "X-CSRF-Token": "local-test-csrf" } });
    }
  });
  it("keeps HTTP failure as failure, including a denied logout", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 403, json: async () => ({ detail: "csrf_failed" }) }));
    expect((await logout()).ok).toBe(false);
    expect((await adminLogout()).ok).toBe(false);
  });
  it("distinguishes payment, purchase and execution states", () => {
    expect(paymentStatusLabel("succeeded")).toBe("Успешно");
    expect(generationStatusLabel("succeeded")).toBe("Готов");
    expect(orderStatusLabel("fulfilled")).toBe("Готов");
    expect(generationStatusLabel("submission_unknown")).toMatch(/проверки/);
  });
});
