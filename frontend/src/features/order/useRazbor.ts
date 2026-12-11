"use client";

import { useCallback, useEffect, useState } from "react";
import { colorsPending, getRazbor, isRazbor, type Razbor } from "@/features/order/razbor";

const POLL_MS = 2500;
const POLL_LIMIT = 480;
// Отчёт создаёт планировщик раз в 15 секунд, проверка фото ещё несколько. Раньше
// хватало ~12 секунд, и страница показывала общий сбой вместо «нужно другое фото».
const MISS_MS = 1500;
const MISS_LIMIT = 80;

/**
 * Ход разбора. Заказ без разбора отвечает «не найден», и тогда hook ещё спрашивает.
 * Опрос идёт, пока разбор не закончился, но не бесконечно.
 */
export function useRazbor(orderId: string, paid: boolean, orderStatus?: string | null) {
  const [razbor, setRazbor] = useState<Razbor | null>(null);
  const [polls, setPolls] = useState(0);
  const [misses, setMisses] = useState(0);

  const load = useCallback(async () => {
    const r = await getRazbor(orderId);
    if (r.ok && isRazbor(r.data)) setRazbor(r.data);
    else setMisses((n) => n + 1);
  }, [orderId]);

  useEffect(() => {
    if (!paid || razbor) return;
    setMisses(0);
    void load();
  }, [paid, razbor, load, orderStatus]);

  useEffect(() => {
    if (!paid || razbor || misses === 0 || misses > MISS_LIMIT) return;
    const t = setTimeout(() => void load(), MISS_MS);
    return () => clearTimeout(t);
  }, [paid, razbor, misses, load]);

  // После готовности опрос идёт ещё, пока перерисовывается картинка или рисуются оттенки доплаты.
  const running =
    razbor !== null &&
    (razbor.status === "queued" ||
      razbor.status === "running" ||
      (razbor.regenerating?.length ?? 0) > 0 ||
      colorsPending(razbor.color_sets));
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
  return { razbor, stalled, recheck, refresh: recheck };
}
