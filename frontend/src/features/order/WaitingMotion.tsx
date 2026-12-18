"use client";

import { useEffect, useState } from "react";
import { PhotoSilhouette } from "@/features/order/PhotoSilhouette";
import { cx } from "@/shared/ui/styles";

export const PHRASE_INTERVAL_MS = 4500;

export const PHOTO_CHECK_PHRASES = [
  "Смотрим освещение и ракурс…",
  "Находим черты лица…",
  "Проверяем чёткость кадра…",
] as const;

export const PREVIEW_ANALYSIS_PHRASES = [
  "Изучаем пропорции лица…",
  "Определяем форму лица…",
  "Подбираем ваш цветотип…",
  "Собираем личную палитру…",
] as const;

export const PREVIEW_DRAW_PHRASES = [
  "Примеряем первую стрижку…",
  "Подбираем оттенок волос…",
  "Делаем укладку…",
  "Наводим финальный штрих…",
] as const;

export const RAZBOR_PHRASES = [
  "Изучаем пропорции лица…",
  "Подбираем 8 стрижек под ваш типаж…",
  "Примеряем новые образы…",
  "Подбираем оттенки окрашивания…",
  "Делаем лёгкий макияж и акценты…",
  "Укладываем причёски…",
  "Собираем палитру одежды…",
  "Верстаем персональный PDF на A4…",
] as const;

export const COLORS_PHRASES = [
  "Подбираем новые оттенки…",
  "Примеряем цвет волос…",
  "Доводим свет и укладку…",
] as const;

/** Плавно меняет живые салонные фразы ожидания по кругу, чтобы человек видел движение процесса. */
export function useRotatingPhrase(
  phrases: readonly string[],
  intervalMs = PHRASE_INTERVAL_MS,
  active = true,
): { index: number; text: string } {
  const [index, setIndex] = useState(0);

  useEffect(() => {
    setIndex(0);
    if (!active || phrases.length <= 1) return;
    const timer = setInterval(() => {
      setIndex((current) => (current + 1) % phrases.length);
    }, intervalMs);
    return () => clearInterval(timer);
  }, [phrases, intervalMs, active]);

  const safeIndex = phrases.length > 0 ? index % phrases.length : 0;
  return { index: safeIndex, text: phrases[safeIndex] ?? "" };
}

/** Пульсирующая тёплая точка + плавно сменяющаяся фраза. */
export function WaitingPhraseLine({
  phrases,
  intervalMs = PHRASE_INTERVAL_MS,
  className,
}: {
  phrases: readonly string[];
  intervalMs?: number;
  className?: string;
}) {
  const { index, text } = useRotatingPhrase(phrases, intervalMs);
  return (
    <span className={cx("inline-flex items-center gap-2.5", className)}>
      <span
        aria-hidden
        className="waiting-dot size-2.5 shrink-0 rounded-pill border border-ink bg-accent"
      />
      <span key={index} className="waiting-phrase font-bold text-ink">
        {text}
      </span>
    </span>
  );
}

/** Полоска прогресса с мягким бегущим бликом (определённая или плавающая). */
export function ShimmerProgressBar({
  percent,
  label,
  slim = false,
}: {
  percent?: number;
  label?: string;
  slim?: boolean;
}) {
  const indeterminate = percent === undefined;
  return (
    <div
      role={indeterminate ? undefined : "progressbar"}
      aria-label={label}
      aria-valuemin={indeterminate ? undefined : 0}
      aria-valuemax={indeterminate ? undefined : 100}
      aria-valuenow={indeterminate ? undefined : percent}
      className={cx(
        "w-full overflow-hidden rounded-pill border-ink bg-card",
        slim ? "h-2.5 border-control" : "h-3.5 border-control",
      )}
    >
      {indeterminate ? (
        <div className="waiting-bar-indeterminate waiting-bar-shimmer h-full rounded-pill bg-pop" />
      ) : (
        <div
          className="waiting-bar-shimmer h-full rounded-pill bg-pop transition-all duration-1000 ease-linear"
          style={{ width: `${percent}%` }}
        />
      )}
    </div>
  );
}

/** Переливающийся силуэт портрета с текущей фразой внутри, пока RouterAI дорисовывает образ. */
export function PortraitPlaceholder({
  phrases = PREVIEW_DRAW_PHRASES,
  className,
}: {
  phrases?: readonly string[];
  className?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cx(
        "waiting-portrait waiting-bar-shimmer relative flex aspect-photo w-full flex-col items-center justify-between overflow-hidden rounded-media border-2 border-ink p-4 text-center",
        className,
      )}
    >
      <span className="inline-flex items-center gap-1.5 rounded-pill border border-ink bg-card/90 px-2.5 py-1 text-xs font-extrabold uppercase tracking-wider text-ink">
        <span
          aria-hidden
          className="waiting-dot size-2 shrink-0 rounded-pill bg-accent"
        />
        Рисуем образ
      </span>

      <PhotoSilhouette className="w-24 text-ink opacity-20 sm:w-28" />

      <div className="w-full rounded-media border border-ink/80 bg-card/95 px-3 py-2 text-xs shadow-pop-sm">
        <WaitingPhraseLine phrases={phrases} className="justify-center text-xs" />
      </div>
    </div>
  );
}
