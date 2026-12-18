"use client";
import { COLORS_PHRASES, WaitingPhraseLine } from "@/features/order/WaitingMotion";
import { useEffect, useState } from "react";
import { buyColors, razborImageUrl, type ColorSet } from "@/features/order/razbor";
import { Gallery, type Slide } from "@/features/order/Gallery";
import { nav, safeRedirect } from "@/features/order/orders";
import { cx, outlineButton, primaryButton, strongLink } from "@/shared/ui/styles";
import { ErrorText } from "@/shared/ui/ErrorText";

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (typeof v === "object" && v !== null ? (v as Obj) : {});
const text = (v: unknown): string => (typeof v === "string" ? v : "");
const cutName = (l: Obj) => text(obj(l.cut).name);

const ACTIVE: ColorSet["status"][] = ["queued", "running", "done"];

const DOTS = ["bg-yellow", "bg-lilac", "bg-peach", "bg-pink-soft"];

/**
 * Плавная готовность набора. Сервер отдаёт 4 картинки разом в конце, поэтому ползём по времени
 * к 92% (примерно за две минуты) и никогда не откатываемся.
 */
function useSetProgress(done: number, total: number): number {
  const floor = done >= total ? 100 : 4;
  const ceil = done >= total ? 100 : 92;
  const [shown, setShown] = useState(floor);
  useEffect(() => {
    setShown((v) => Math.max(v, floor));
    const timer = setInterval(() => {
      setShown((v) => {
        const base = Math.max(v, floor);
        return base >= ceil ? base : Math.min(ceil, base + Math.max(0.2, (ceil - base) * 0.025));
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [floor, ceil]);
  return Math.round(shown);
}

/**
 * Набор рисуется: весь блок становится экраном «Делаем», как у самого разбора. Четыре
 * места под картинки, готовые появляются сразу, остальные мигают до готовности.
 */
function Drawing({ title, orderId, set, variants, versions }: {
  title: string;
  orderId: string;
  set: ColorSet;
  variants: string[];
  versions: Record<string, string>;
}) {
  const keys = set.looks.map((l) => text(obj(l).key)).filter(Boolean);
  const total = Math.max(keys.length, 4);
  const done = keys.filter((k) => variants.includes(k)).length;
  const percent = useSetProgress(done, total);
  const shades = set.looks.map((l) => text(obj(obj(l).shade).name));
  const tiles = Array.from({ length: total }, (_, i) => ({ key: keys[i] ?? `slot-${i}`, shade: shades[i] ?? "" }));
  return (
    <div role="status" className="mt-4 flex flex-col items-center text-center">
      <div className="flex gap-2" aria-hidden>
        {DOTS.map((c, i) => (
          <span
            key={c}
            style={{ animationDelay: `${i * 0.15}s` }}
            className={cx("size-4 animate-bounce rounded-pill border-control border-ink", c)}
          />
        ))}
      </div>
      <p className="mt-4 font-display text-lead leading-heading">Делаем {title} в 4 оттенках</p>
      <p className="mt-1 text-sm text-muted">Обычно пара минут. Страницу можно не закрывать: картинки появятся здесь.</p>
      <div className="mt-3 rounded-pill border-control border-ink bg-raised px-4 py-1.5 text-sm shadow-pop-sm">
        <WaitingPhraseLine phrases={COLORS_PHRASES} />
      </div>
      <div className="mt-4 flex w-full items-center gap-3">
        <div
          role="progressbar"
          aria-label="Готовность оттенков"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          className="h-4 flex-1 overflow-hidden rounded-pill border-control border-ink bg-card"
        >
          <div className="waiting-bar-shimmer h-full rounded-pill bg-pop transition-all duration-1000 ease-linear" style={{ width: `${percent}%` }} />
        </div>
        <span className="w-12 text-right text-sm font-extrabold">{percent}%</span>
      </div>
      <ul className="mt-4 grid w-full grid-cols-2 gap-3" aria-label="Оттенки">
        {tiles.map(({ key, shade }) => (
          <li key={key}>
            {variants.includes(key) ? (
              // eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie
              <img
                src={razborImageUrl(orderId, key, versions[key])}
                alt={shade}
                className="aspect-portrait w-full rounded-media border-2 border-ink bg-media object-cover"
              />
            ) : (
              <div className="waiting-bar-shimmer relative aspect-portrait w-full overflow-hidden rounded-media border-2 border-ink bg-media">
                {/* eslint-disable-next-line @next/next/no-img-element -- исходный образ, приватная картинка с cookie */}
                <img
                  src={razborImageUrl(orderId, set.look, versions[set.look])}
                  alt=""
                  className="size-full animate-pulse object-cover opacity-40 blur-sm grayscale"
                />
                <span
                  aria-hidden
                  className="absolute top-1/2 left-1/2 size-8 -translate-1/2 animate-spin rounded-pill border-4 border-stone border-t-accent"
                />
              </div>
            )}
            {shade && <p className="mt-1 text-sm font-bold">{shade}</p>}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Доплата «Образ в других цветах»: клиент выбирает одну стрижку из своего разбора и за
 * отдельную оплату получает её в 4 других оттенках. Купленные наборы показываем тут же.
 */
export function ColorsOffer({ orderId, looks, variants, versions, sets, price, onChanged }: {
  orderId: string;
  looks: Obj[];
  variants: string[];
  versions: Record<string, string>;
  sets: readonly ColorSet[];
  price: number;
  onChanged?: () => void;
}) {
  const byLook = new Map(sets.map((s) => [s.look, s]));
  const shown = looks.filter((l) => variants.includes(text(l.key)));
  const free = shown.filter((l) => !ACTIVE.includes(byLook.get(text(l.key))?.status ?? "failed"));
  const [pick, setPick] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const chosen = free.some((l) => text(l.key) === pick) ? pick : text(free[0]?.key) || null;
  if (price <= 0 || shown.length === 0) return null;

  const titleOf = (key: string, setLooks?: readonly unknown[]) => {
    const i = shown.findIndex((l) => text(l.key) === key);
    const l = shown[i];
    const fromSet = setLooks?.map(obj).map(cutName).find(Boolean) ?? "";
    const cut = fromSet || (l ? cutName(l) : "");
    if (!cut) return i >= 0 ? `образ ${i + 1}` : "образ";
    return i >= 0 ? `образ ${i + 1}, ${cut.toLowerCase()}` : cut.toLowerCase();
  };

  const buy = async () => {
    if (!chosen) return;
    setBusy(true);
    setError(null);
    const res = await buyColors(orderId, chosen);
    const url = res.ok ? safeRedirect(res.data.payment?.confirmation_url) : null;
    if (res.ok && url && res.data.status === "awaiting_payment") {
      nav.go(url);
      return;
    }
    setBusy(false);
    if (!res.ok && res.code !== "colors_bought") setError("Не получилось открыть оплату, попробуй ещё раз.");
    onChanged?.();
  };

  const done = sets.filter((s) => s.status === "done");
  const drawing = sets.filter((s) => s.status === "queued" || s.status === "running");
  const failed = sets.filter((s) => s.status === "failed");
  const waiting = sets.filter((s) => s.status === "awaiting_payment");

  return (
    <section
      aria-labelledby="colors-offer"
      className="mt-6 rounded-card border-heavy border-ink bg-raised p-5 shadow-pop print:hidden"
    >
      <h2 id="colors-offer" className="font-display text-section uppercase leading-heading">
        Тот же образ, другой цвет
      </h2>

      {done.map((s) => {
        const slides: Slide[] = s.looks
          .map(obj)
          .filter((l) => variants.includes(text(l.key)))
          .map((l) => ({
            key: text(l.key),
            alt: `${titleOf(s.look, s.looks)}, ${text(obj(l.shade).name)}`,
            src: razborImageUrl(orderId, text(l.key), versions[text(l.key)]),
            title: [text(obj(l.shade).name), cutName(l)].filter(Boolean).join(", "),
            note: text(obj(l.technique).name),
          }));
        return (
          <div key={s.look} className="mt-4">
            <p className="text-sm font-bold">Готово: {titleOf(s.look, s.looks)} в 4 оттенках</p>
            <Gallery slides={slides} />
          </div>
        );
      })}

      {drawing.map((s) => (
        <Drawing key={s.look} title={titleOf(s.look, s.looks)} orderId={orderId} set={s} variants={variants} versions={versions} />
      ))}

      {failed.map((s) => (
        <p key={s.look} className="mt-4 rounded-media border-2 border-ink bg-yellow px-3 py-2 text-sm">
          Не получилось нарисовать {titleOf(s.look)} в других оттенках. Вернём {price} ₽ на карту, писать никуда не нужно.
        </p>
      ))}

      {waiting.length > 0 && (
        <div className="mt-4 text-sm">
          <p>Ждём подтверждение оплаты за {waiting.map((s) => titleOf(s.look)).join(", ")}.</p>
          <button type="button" onClick={() => onChanged?.()} className={cx("mt-2", outlineButton)}>
            Проверить оплату
          </button>
        </div>
      )}

      {free.length > 0 && drawing.length === 0 && (
        <>
          <p className="mt-3 text-sm text-muted">
            {done.length > 0
              ? "Можно перекрасить и другой образ: выбери его, и мы нарисуем ещё 4 оттенка."
              : "Нравится стрижка, но хочется попробовать другой цвет? Выбери образ, и мы нарисуем его на тебе в 4 других оттенках, которые идут твоему цветотипу. Лицо, стрижка и одежда останутся те же."}
          </p>
          <div role="radiogroup" aria-label="Какой образ перекрасить" className="mt-4 grid gap-2">
            {free.map((l) => {
              const key = text(l.key);
              const on = key === chosen;
              return (
                <button
                  key={key}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => setPick(key)}
                  className={cx(
                    "flex items-center gap-4 rounded-media border-2 p-2 text-left transition",
                    on ? "border-ink bg-pop shadow-pop" : "border-line bg-card",
                  )}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
                  <img
                    src={razborImageUrl(orderId, key, versions[key])}
                    alt={titleOf(key)}
                    className="aspect-portrait w-16 shrink-0 rounded-media bg-media object-cover"
                  />
                  <span className="min-w-0 pr-2 text-base font-bold leading-tight">{cutName(l)}</span>
                </button>
              );
            })}
          </div>
          <button
            type="button"
            onClick={() => void buy()}
            disabled={!chosen || busy}
            className={cx("mt-5 w-full", primaryButton)}
          >
            {busy ? "Открываем оплату…" : `4 оттенка за ${price} ₽`}
          </button>
          {error && <ErrorText className="mt-2">{error}</ErrorText>}
          <p className="mt-3 text-xs leading-relaxed text-muted">
            Отдельная оплата, свой чек. Картинки появятся здесь же через пару минут и отдельной
            страницей в PDF. Условия в{" "}
            <a href="/offer" className={cx(strongLink, "inline-flex min-h-9 items-center px-1 py-1")}>
              оферте
            </a>
            .
          </p>
        </>
      )}
    </section>
  );
}

