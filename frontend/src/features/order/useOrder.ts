"use client";

import { useCallback, useEffect, useState } from "react";
import {
  resumePayment,
  getOrder,
  nav,
  safeRedirect,
  type Order,
} from "@/features/order/orders";

// Опрос интерфейса ограничен по времени; это не срок выполнения заказа.
const POLL: Partial<Record<View, { ms: number; limit: number }>> = {
  // Банк иногда подтверждает оплату несколько минут: ждём до 10 минут, потом кнопка «Проверить ещё раз».
  waiting: { ms: 3000, limit: 200 },
  unknown: { ms: 3000, limit: 200 },
  making: { ms: 5000, limit: 720 },
  refunding: { ms: 5000, limit: 120 },
};

export type View =
  | "making"
  | "ready"
  | "expired"
  | "failed"
  | "needs_review"
  | "refunding"
  | "refunded"
  | "canceled"
  | "waiting"
  | "unknown";

export function viewOf(o: Order): View {
  if (o.status === "paid" || o.status === "generating") return "making";
  if (o.status === "failed") return "failed";
  if (o.status === "needs_review") return "needs_review";
  if (o.status === "fulfilled") return o.video_ready ? "ready" : "expired";
  if (o.status === "refunding") return "refunding";
  if (o.status === "refunded") return "refunded";
  const s = o.payment?.status;
  if (s === "canceled") return "canceled";
  if (s === "unknown") return "unknown";
  return "waiting";
}

/** Заказ с сервера: опрос статуса, повторить оплату. Без вёрстки. */
export function useOrder(id: string) {
  const [order, setOrder] = useState<Order | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [polls, setPolls] = useState(0);

  const load = useCallback(async () => {
    const r = await getOrder(id);
    if (r.ok) setOrder(r.data);
    else setError(r.message);
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  // Пока платёж или ролик не готовы, переспрашиваем сервер, но не бесконечно.
  const view = order ? viewOf(order) : null;
  useEffect(() => {
    const poll = view ? POLL[view] : undefined;
    if (!poll || polls >= poll.limit) return;
    const t = setTimeout(() => {
      setPolls((n) => n + 1);
      void load();
    }, poll.ms);
    return () => clearTimeout(t);
  }, [view, polls, load]);

  const done =
    view === "making" ||
    view === "failed" ||
    view === "needs_review" ||
    view === "ready" ||
    view === "expired" ||
    view === "refunding" ||
    view === "refunded";

  const poll = view ? POLL[view] : undefined;
  const stalled = Boolean(poll && polls >= poll.limit);
  function recheck() {
    setPolls(0);
    void load();
  }
  async function retry() {
    if (!order) return;
    setBusy(true);
    setError(null);
    const r = await resumePayment(order.id);
    const url = r.ok ? safeRedirect(r.data.payment?.confirmation_url) : null;
    if (r.ok && r.data.status !== "awaiting_payment") {
      setOrder(r.data);
      setBusy(false);
      return;
    }
    if (url) {
      nav.go(url);
      return;
    }
    setBusy(false);
    setError(r.ok ? "Не получилось открыть оплату." : r.message);
  }

  return { order, error, busy, view, done, stalled, recheck, retry };
}
