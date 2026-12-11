"use client";
import { useState } from "react";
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

  const titleOf = (key: string) => {
    const i = shown.findIndex((l) => text(l.key) === key);
    const l = shown[i];
    return l ? `образ ${i + 1}, ${cutName(l).toLowerCase()}` : "образ";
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
            alt: `${titleOf(s.look)}, ${text(obj(l.shade).name)}`,
            src: razborImageUrl(orderId, text(l.key), versions[text(l.key)]),
            title: `${text(obj(l.shade).name)} · ${cutName(l)}`,
            note: text(obj(l.technique).name),
          }));
        return (
          <div key={s.look} className="mt-4">
            <p className="text-sm font-bold">Готово: {titleOf(s.look)} в 4 оттенках</p>
            <Gallery slides={slides} />
          </div>
        );
      })}

      {drawing.map((s) => (
        <p key={s.look} role="status" className="mt-4 flex items-center gap-3 text-sm">
          <span aria-hidden className="size-6 shrink-0 animate-spin rounded-pill border-4 border-line border-t-accent" />
          Рисуем {titleOf(s.look)} в 4 оттенках. Это пара минут, страница обновится сама.
        </p>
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

      {free.length > 0 && (
        <>
          <p className="mt-3 text-sm text-muted">
            {sets.some((x) => ACTIVE.includes(x.status))
              ? "Можно перекрасить и другой образ: выбери его, и мы нарисуем ещё 4 оттенка."
              : "Нравится стрижка, но хочется попробовать другой цвет? Выбери образ, и мы нарисуем его на тебе в 4 других оттенках, которые идут твоему цветотипу. Лицо, стрижка и одежда останутся те же."}
          </p>
          <div role="radiogroup" aria-label="Какой образ перекрасить" className="-mx-5 mt-4 flex snap-x snap-mandatory gap-3 overflow-x-auto scroll-px-5 px-5 pb-3 pt-1">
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
                    "flex w-3/10 shrink-0 snap-start flex-col rounded-media border-2 p-1.5 text-center transition",
                    on ? "border-ink bg-pop shadow-pop" : "border-line bg-card",
                  )}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
                  <img
                    src={razborImageUrl(orderId, key, versions[key])}
                    alt={titleOf(key)}
                    className="aspect-portrait w-full rounded-media bg-media object-cover"
                  />
                  <span className="flex min-h-8 items-center justify-center px-1 pt-1.5 pb-0.5 text-xs font-bold leading-tight">{cutName(l)}</span>
                </button>
              );
            })}
          </div>
          {free.length > 3 && <p className="text-center text-xs text-muted">Листай вбок, тут все {free.length} {obrazov(free.length)}</p>}
          <button
            type="button"
            onClick={() => void buy()}
            disabled={!chosen || busy}
            className={cx("mt-5 w-full", primaryButton)}
          >
            {busy ? "Открываем оплату…" : `4 оттенка за ${price} ₽`}
          </button>
          {error && <ErrorText className="mt-2">{error}</ErrorText>}
          <p className="mt-3 text-xs text-muted">
            Отдельная оплата, свой чек. Картинки появятся здесь же через пару минут и в PDF не
            войдут. Условия в{" "}
            <a href="/offer" className={strongLink}>
              оферте
            </a>
            .
          </p>
        </>
      )}
    </section>
  );
}

function obrazov(n: number): string {
  const d = n % 10;
  const dd = n % 100;
  if (d >= 2 && d <= 4 && (dd < 12 || dd > 14)) return "образа";
  if (d === 1 && dd !== 11) return "образ";
  return "образов";
}
