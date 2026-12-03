"use client";

import { useCallback, useEffect, useState } from "react";
import { getRazbor, isRazbor, type Razbor } from "@/features/order/razbor";

const POLL_MS = 2500;
const POLL_LIMIT = 480;

/**
 * Ход разбора. Заказ без разбора отвечает «не найден», и тогда hook молчит.
 * Опрос идёт, пока разбор не закончился, но не бесконечно.
 */
export function useRazbor(orderId: string, paid: boolean) {
  const [razbor, setRazbor] = useState<Razbor | null>(null);
  const [polls, setPolls] = useState(0);

  const load = useCallback(async () => {
    const r = await getRazbor(orderId);
    if (r.ok && isRazbor(r.data)) setRazbor(r.data);
  }, [orderId]);

  useEffect(() => {
    if (paid && !razbor) void load();
  }, [paid, razbor, load]);

  const running = razbor !== null && (razbor.status === "queued" || razbor.status === "running");
  useEffect(() => {
    if (!running || polls >= POLL_LIMIT) return;
    const t = setTimeout(() => {
      setPolls((n) => n + 1);
      void load();
    }, POLL_MS);
    return () => clearTimeout(t);
  }, [running, polls, load]);

  const stalled = running && polls >= POLL_LIMIT;
  const recheck = () => {
    setPolls(0);
    void load();
  };
  return { razbor, stalled, recheck };
}
