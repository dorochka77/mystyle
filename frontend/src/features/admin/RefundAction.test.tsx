import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { RefundAction, canRefund } from "@/features/admin/RefundAction";
import type { AdminPayment } from "@/features/admin/admin";

const payment: AdminPayment = {
  id: "p1", order_id: "o1", email: "a@b.ru", template: "T", amount_kopecks: 49900,
  payment_status: "succeeded", order_status: "fulfilled", generation_status: "succeeded",
  provider_payment_id: "yk1", receipt_status: null, email_status: null, receipt_url: null,
  created_at: "2026-11-25T10:00:00Z", refund_status: null,
};

afterEach(() => vi.unstubAllGlobals());

describe("refund in admin payments", () => {
  it("is offered only for paid orders without a final refund", () => {
    expect(canRefund(payment)).toBe(true);
    expect(canRefund({ ...payment, order_status: "generating" })).toBe(false);
    expect(canRefund({ ...payment, payment_status: "pending" })).toBe(false);
    expect(canRefund({ ...payment, refund_status: "succeeded" })).toBe(false);
    expect(canRefund({ ...payment, refund_status: "unknown" })).toBe(true);
  });

  it("asks for confirmation and sends the chosen reason", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({
      order_id: "o1", order_status: "refunding", refund_id: "r1", status: "pending",
      amount_kopecks: 49900, currency: "RUB", provider_refund_id: "yr1", created_at: "2026-11-25T10:01:00Z",
    }), { status: 200, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    const onDone = vi.fn();
    render(<RefundAction payment={payment} onDone={onDone} />);
    fireEvent.click(screen.getByRole("button", { name: "Вернуть деньги" }));
    expect(fetchMock).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /Причина/ }));
    fireEvent.click(screen.getByRole("option", { name: /Двойная оплата/ }));
    fireEvent.click(screen.getByRole("button", { name: "Подтвердить возврат" }));
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("Возврат в обработке"));
    expect(onDone).toHaveBeenCalled();
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/admin/orders/o1/refund");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ reason: "duplicate" });
  });

  it("keeps the action available after a provider failure", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "refund_unavailable" }), { status: 503 })));
    render(<RefundAction payment={payment} />);
    fireEvent.click(screen.getByRole("button", { name: "Вернуть деньги" }));
    fireEvent.click(screen.getByRole("button", { name: "Подтвердить возврат" }));
    await waitFor(() => expect(screen.getByText(/второй возврат не создастся/)).toBeTruthy());
    expect(screen.getByRole("button", { name: "Подтвердить возврат" })).toBeTruthy();
  });
});
