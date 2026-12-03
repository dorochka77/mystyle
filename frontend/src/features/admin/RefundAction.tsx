"use client";
import { useEffect, useState } from "react";
import { refundOrder, type AdminPayment, type RefundReason } from "@/features/admin/admin";
import { refundStatusLabel } from "@/features/order/status";
import { ErrorText } from "@/shared/ui/ErrorText";
import { money } from "@/shared/lib/format";
import { btn, btnGhost, input } from "@/features/admin/styles";
import { Select } from "@/shared/ui/Select";

type Reason = NonNullable<RefundReason>;
const REASONS: [Reason, string][] = [
  ["customer_request", "Просьба покупателя"],
  ["service_error", "Наша ошибка"],
  ["duplicate", "Двойная оплата"],
  ["other", "Другое"],
];
/** Заказы, по которым сервер принимает возврат (application/payments/refunds.py: REFUNDABLE). */
const REFUNDABLE = new Set(["paid", "fulfilled", "failed", "needs_review", "refunding"]);
const FINAL = new Set(["succeeded", "canceled"]);

export function canRefund(p: Pick<AdminPayment, "payment_status" | "order_status" | "refund_status">) {
  return p.payment_status === "succeeded" && REFUNDABLE.has(p.order_status) && !FINAL.has(p.refund_status ?? "");
}

/** Возврат из таблицы платежей: подтверждение, причина, безопасный повтор. */
export function RefundAction({ payment, onDone }: { payment: AdminPayment; onDone?: () => void }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<Reason>("customer_request");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(payment.refund_status ?? null);
  useEffect(() => {
    setStatus(payment.refund_status ?? null);
  }, [payment.refund_status]);

  const submit = async () => {
    setBusy(true);
    setError(null);
    const r = await refundOrder(payment.order_id, reason);
    setBusy(false);
    if (!r.ok) {
      setError(r.message);
      if (r.code === "refund_unavailable") setStatus("unknown");
      return;
    }
    setStatus(r.data.status);
    setOpen(false);
    onDone?.();
  };

  const current = { ...payment, refund_status: status as AdminPayment["refund_status"] };
  return (
    <div className="grid gap-1">
      {status && <p role="status">{refundStatusLabel(status)}</p>}
      {canRefund(current) && !open && (
        <button type="button" className={btnGhost} onClick={() => setOpen(true)}>
          {status ? "Проверить возврат" : "Вернуть деньги"}
        </button>
      )}
      {open && (
        <div className="grid gap-2" role="group" aria-label="Подтверждение возврата">
          <p className="text-xs text-muted">
            Вернуть {money(payment.amount_kopecks)} на карту покупателя. Отменить возврат нельзя.
          </p>
          <label className="text-xs">
            Причина
            <Select
              className={input}
              value={reason}
              options={REASONS.map(([value, label]) => ({ value, label }))}
              onChange={(next) => setReason(next as Reason)}
            />
          </label>
          <div className="flex gap-2">
            <button type="button" className={btn} disabled={busy} onClick={() => void submit()}>
              {busy ? "Отправляем…" : "Подтвердить возврат"}
            </button>
            <button type="button" className={btnGhost} disabled={busy} onClick={() => setOpen(false)}>
              Отмена
            </button>
          </div>
        </div>
      )}
      {error && <ErrorText>{error}</ErrorText>}
    </div>
  );
}
