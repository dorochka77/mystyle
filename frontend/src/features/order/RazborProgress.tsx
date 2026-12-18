"use client";
import { useEffect, useState } from "react";
import { retakeText, STEPS, type Razbor } from "@/features/order/razbor";
import { RAZBOR_PHRASES, WaitingPhraseLine } from "@/features/order/WaitingMotion";
import { cx, outlineButton, primaryButton } from "@/shared/ui/styles";

type State = "done" | "now" | "next";

function stateOf(i: number, razbor: Razbor): State {
  const current = STEPS.findIndex((s) => s.id === razbor.step);
  if (razbor.status === "succeeded" || i < current) return "done";
  return i === current ? "now" : "next";
}

/** Сколько картинок сервер рисует одновременно (max_parallel в runner.py). */
export const DRAWING_AT_ONCE = 3;

/**
 * Опорные точки готовности: что уже точно сделано (floor) и до какой отметки можно ползти, пока ждём следующий шаг (ceil).
 * На рисовании потолок честно учитывает картинки, которые рисуются прямо сейчас: раньше полоса
 * упиралась в 42% и стояла, пока не придёт первая картинка.
 */
export function milestonesOf(razbor: Razbor): { floor: number; ceil: number } {
  if (razbor.status === "succeeded" || razbor.step === "done") return { floor: 100, ceil: 100 };
  if (razbor.step === "check") return { floor: 3, ceil: 20 };
  if (razbor.step === "analysis") return { floor: 20, ceil: 34 };
  const total = Math.max(razbor.images_total, 1);
  const per = 60 / total;
  const floor = 35 + razbor.images_done * per;
  const inFlight = Math.min(total, razbor.images_done + DRAWING_AT_ONCE);
  return { floor: Math.round(floor), ceil: Math.min(97, Math.round(35 + inFlight * per - 1)) };
}

/** Плавная готовность: каждую секунду прибавляем немного, не обгоняя следующий шаг и никогда не откатываясь назад. */
export function useSmoothProgress(razbor: Razbor): number {
  const { floor, ceil } = milestonesOf(razbor);
  const [shown, setShown] = useState(floor);
  useEffect(() => {
    setShown((v) => Math.max(v, floor));
    if (floor >= 100) return;
    const timer = setInterval(() => {
      setShown((v) => {
        const base = Math.max(v, floor);
        if (base >= ceil) return base;
        // Чем ближе к потолку, тем медленнее, но без полной остановки, пока он не достигнут.
        return Math.min(ceil, base + Math.max(0.15, (ceil - base) * 0.04));
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [floor, ceil]);
  return Math.round(shown);
}

/** Экран ожидания: плавная полоса готовности, четыре шага и счётчик картинок. Сами картинки показываем только в готовом разборе. */
export function RazborProgress({
  razbor,
  stalled,
  recheck,
}: {
  /** Заказ: сейчас не нужен экрану, оставлен для вызывающего кода. */
  orderId: string;
  razbor: Razbor;
  stalled: boolean;
  recheck: () => void;
}) {
  const percent = useSmoothProgress(razbor);
  if (razbor.status === "failed") {
    return (
      <div className="flex flex-col items-center" role="alert">
        <h1 className="font-display text-display leading-heading">
          {razbor.retake_reason ? "Нужно другое фото" : "Не получилось сделать разбор"}
        </h1>
        <p className="mt-2 text-sm text-muted">
          {razbor.retake_reason
            ? retakeText(razbor.retake_reason)
            : "Что-то пошло не так на нашей стороне. Мы уже знаем и вернём деньги, если разбор не получится."}
        </p>
        <a href="/s/razbor" className={cx("mt-4 inline-flex", primaryButton)}>
          {razbor.retake_reason ? "Загрузить другое фото" : "Попробовать ещё раз"}
        </a>
      </div>
    );
  }

  const DOTS = ["bg-yellow", "bg-lilac", "bg-peach", "bg-pink-soft"];
  return (
    <div className="flex w-full flex-col items-center">
      <div className="flex gap-2" aria-hidden>
        {DOTS.map((c, i) => (
          <span
            key={c}
            style={{ animationDelay: `${i * 0.15}s` }}
            className={cx("size-5 animate-bounce rounded-pill border-control border-ink", c)}
          />
        ))}
      </div>
      <h1 className="mt-6 font-display text-display leading-display tracking-display">Делаем ваш разбор</h1>
      <p className="mt-3 max-w-intro text-body text-muted">
        Обычно это занимает несколько минут. Страницу можно не закрывать: всё появится здесь.
      </p>
      <div className="mt-4 rounded-pill border-control border-ink bg-raised px-4 py-2 text-sm shadow-pop-sm">
        <WaitingPhraseLine phrases={RAZBOR_PHRASES} />
      </div>
      <div className="mt-5 flex w-full items-center gap-3">
        <div
          role="progressbar"
          aria-label="Готовность разбора"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          className="h-5 flex-1 overflow-hidden rounded-pill border-heavy border-ink bg-card"
        >
          <div className="waiting-bar-shimmer h-full rounded-pill bg-pop transition-all duration-1000 ease-linear" style={{ width: `${percent}%` }} />
        </div>
        <span className="w-12 text-right text-control font-extrabold">{percent}%</span>
      </div>
      <ol className="mt-6 w-full space-y-4 rounded-card border-heavy border-ink bg-card p-5 text-left shadow-glow">
        {STEPS.map((s, i) => {
          const st = stateOf(i, razbor);
          const counter = s.id === "draw" && st !== "next" && razbor.images_total > 0;
          return (
            <li
              key={s.id}
              data-state={st}
              aria-current={st === "now" ? "step" : undefined}
              className={cx("flex items-start gap-3", st === "next" && "text-muted")}
            >
              <span
                aria-hidden
                className={cx(
                  "mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-pill text-xs font-extrabold",
                  st === "done" && "border-control border-ink bg-yellow",
                  st === "now" && "border-4 border-stone border-t-accent animate-spin",
                  st === "next" && "border-control border-line",
                )}
              >
                {st === "done" ? "✓" : ""}
              </span>
              <span className="text-sm">
                <b>{s.title}</b>
                {counter && (
                  <span className="ml-2 text-muted">
                    {razbor.images_done} из {razbor.images_total}
                  </span>
                )}
                {s.note && st === "now" && <span className="block text-muted">{s.note}</span>}
              </span>
            </li>
          );
        })}
      </ol>
      {stalled && (
        <div className="mt-5 flex flex-col items-center">
          <p className="text-sm text-muted">
            Разбор идёт дольше обычного. Он не потеряется: можно закрыть страницу и вернуться позже.
          </p>
          <button type="button" onClick={recheck} className={cx("mt-3", outlineButton)}>
            Проверить ещё раз
          </button>
        </div>
      )}
    </div>
  );
}