import type { SyntheticEvent } from "react";
import { REGEN_FREE, razborImageUrl } from "@/features/order/razbor";

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (typeof v === "object" && v !== null ? (v as Obj) : {});
const text = (v: unknown): string => (typeof v === "string" ? v : "");
const num = (v: unknown): number | null => (typeof v === "number" ? v : null);

/** Затемняющие техники: точки идут в глубину, а не к светлым концам. Как в PDF на бэкенде. */
const DARKEN = new Set(["color_drenching", "tone_on_tone", "tortoiseshell"]);

const HEX = /^#[0-9a-fA-F]{6}$/;
type Rgb = [number, number, number];
const GREY: Rgb = [204, 204, 204];
const BLACK: Rgb = [0, 0, 0];
const SAND: Rgb = [217, 185, 143];
const CREAM: Rgb = [230, 211, 179];
const IVORY: Rgb = [239, 227, 204];

const parse = (h: string): Rgb =>
  HEX.test(h) ? [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as Rgb : GREY;
const css = (c: Rgb) => `rgb(${c.map(Math.round).join(", ")})`;

export function mix(a: Rgb, b: Rgb, k: number): Rgb {
  return a.map((v, i) => v + ((b[i] ?? v) - v) * k) as Rgb;
}

/** Три цвета образа: корни, длина, концы. Как в PDF на бэкенде. */
export function lookDots(look: Obj): string[] {
  const h = parse(text(obj(look.shade).hex));
  if (DARKEN.has(text(obj(look.technique).id))) {
    return [mix(h, BLACK, 0.25), h, mix(h, SAND, 0.35)].map(css);
  }
  return [h, mix(h, CREAM, 0.45), mix(h, IVORY, 0.75)].map(css);
}

export function tooLight(look: Obj, native: unknown): boolean {
  const level = num(obj(look.shade).level);
  const base = num(native);
  if (level === null || base === null) return false;
  const d = level - base;
  return d >= 3 || (!DARKEN.has(text(obj(look.technique).id)) && d >= 2);
}

export function masterPhrase(look: Obj): string {
  const s = obj(look.shade);
  const level = num(s.level);
  const cut = text(obj(look.cut).name).toLowerCase();
  const cutPart = cut.includes("стрижка") ? cut : `стрижка ${cut}`;
  return `${text(obj(look.technique).name)} на базе оттенка «${text(s.name)}»${
    level === null ? "" : ` (уровень ${level})`
  }, ${cutPart}.`;
}

const sentence = (...parts: unknown[]) =>
  parts
    .map((p) => text(p).trim())
    .filter(Boolean)
    .map((t) => (/[.!?]$/.test(t) ? t : `${t}.`))
    .join(" ");

/** На слабой мобильной сети картинка иногда не догружается: пробуем ещё раз, один раз. */
function retryOnce(e: SyntheticEvent<HTMLImageElement>) {
  const img = e.currentTarget;
  if (img.dataset.retried) return;
  img.dataset.retried = "1";
  img.src = `${img.src}${img.src.includes("?") ? "&" : "?"}r=1`;
}

export type Regen = {
  // Сколько бесплатных перерисовок осталось на весь заказ.
  left: number;
  // Картинки, которые сейчас рисуются заново.
  busy: string[];
  error: { variant: string; message: string } | null;
  onRegenerate: (variant: string) => void;
};

/** Кнопка под картинкой образа: пока рисуется, вместо неё статус; на нуле исчезает. */
function RegenControl({ variant, regen }: { variant: string; regen: Regen }) {
  const busy = regen.busy.includes(variant);
  if (busy) {
    return (
      <p className="py-3 text-center text-sm font-bold" role="status">
        Рисуем образ заново, это меньше минуты…
      </p>
    );
  }
  if (regen.left <= 0) return null;
  return (
    <div>
      <button
        type="button"
        onClick={() => regen.onRegenerate(variant)}
        className="w-full rounded-pill border-2 border-ink bg-card px-4 py-3 text-sm font-bold shadow-pop active:translate-y-px"
      >
        ↻ Перегенерировать образ
      </button>
      <p className="mt-4 text-center text-xs leading-relaxed text-muted">
        Та же стрижка и цвет, новая картинка.
        <br />
        Бесплатно: осталось <b className="text-ink">{regen.left} из {REGEN_FREE}</b>
      </p>
      {regen.error?.variant === variant && (
        <p className="mt-2 text-center text-xs text-danger">{regen.error.message}</p>
      )}
    </div>
  );
}

/** Восемь образов: сетка превью и карточка на каждый со стрижкой, цветом и фразой для мастера. */
export function Looks({ orderId, looks, variants, native, reasons, versions = {}, regen }: {
  orderId: string;
  looks: Obj[];
  variants: string[];
  native: unknown;
  reasons: Record<string, string>;
  versions?: Record<string, string>;
  regen?: Regen;
}) {
  const ready = looks.filter((l) => variants.includes(text(l.key)));
  if (ready.length === 0) return null;
  return (
    <section className="mt-6" aria-label="Твои образы">
      <h2 className="font-display text-section uppercase leading-heading">{ready.length} образов под тебя</h2>
      <ul className="mt-4 grid grid-cols-3 gap-2 sm:grid-cols-4 md:grid-cols-5">
        <li className="relative">
          {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
          <img
            src={razborImageUrl(orderId, "portrait")}
            alt="Сейчас"
            onError={retryOnce}
            className="aspect-portrait w-full rounded-media bg-media object-cover"
          />
          <span className="absolute left-1.5 top-1.5 rounded-pill border-2 border-ink bg-card px-2 text-xs font-bold">
            сейчас
          </span>
        </li>
        {ready.map((l, i) => (
          <li key={text(l.key)} className="relative">
            <a href={`#look-${i + 1}`}>
              {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
              <img
                src={razborImageUrl(orderId, text(l.key), versions[text(l.key)])}
                alt={`Образ ${i + 1}`}
                onError={retryOnce}
                className="aspect-portrait w-full rounded-media bg-media object-cover"
              />
              <span className="absolute left-1.5 top-1.5 rounded-pill border-2 border-ink bg-pop px-2 text-xs font-bold">
                {i + 1}
              </span>
              {l.requested === true && (
                <span className="absolute bottom-1.5 left-1.5 rounded-pill border-2 border-ink bg-card px-2 text-xs font-bold">
                  запрос
                </span>
              )}
            </a>
          </li>
        ))}
      </ul>
      {ready.map((l, i) => {
        const cut = obj(l.cut);
        const shade = obj(l.shade);
        const tech = obj(l.technique);
        return (
          <article
            id={`look-${i + 1}`}
            key={text(l.key)}
            className="mt-6 grid break-inside-avoid gap-4 rounded-card border-heavy border-ink bg-card p-5 shadow-pop sm:grid-cols-5"
          >
            <div className="grid content-start gap-4 sm:col-span-2">
              <div className="relative">
                {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
                <img
                  src={razborImageUrl(orderId, text(l.key), versions[text(l.key)])}
                  alt={`Образ ${i + 1}: ${text(shade.name)}, ${text(tech.name)}`}
                  onError={retryOnce}
                  className={`aspect-portrait w-full rounded-media bg-media object-cover ${
                    regen?.busy.includes(text(l.key)) ? "opacity-40" : ""
                  }`}
                />
                {regen?.busy.includes(text(l.key)) && (
                  <span className="absolute inset-0 grid place-items-center">
                    <span className="size-10 animate-spin rounded-pill border-4 border-ink border-t-transparent" />
                  </span>
                )}
              </div>
              {regen && (
                <div className="print:hidden">
                  <RegenControl variant={text(l.key)} regen={regen} />
                </div>
              )}
            </div>
            <div className="text-sm sm:col-span-3">
              <p className="text-xs uppercase tracking-widest text-muted">Образ {i + 1}</p>
              {l.requested === true && (
                <p className="mt-1 text-xs font-bold uppercase tracking-wide">По вашему запросу</p>
              )}
              <h3 className="mt-1 font-display text-lg leading-heading">
                {text(shade.name)} · {text(tech.name)}
              </h3>
              <p className="mt-2 flex gap-2" aria-hidden>
                {lookDots(l).map((c, k) => (
                  <span key={k} className="size-7 rounded-pill border-2 border-ink" style={{ backgroundColor: c }} />
                ))}
              </p>
              <p className="mt-3 text-xs font-bold uppercase tracking-wide text-muted">Стрижка: {text(cut.name)}</p>
              <p className="mt-1">{sentence(cut.description, reasons[text(cut.id)] || cut.why)}</p>
              <p className="mt-3 text-xs font-bold uppercase tracking-wide text-muted">Цвет и техника</p>
              <p className="mt-1">{sentence(shade.note, tech.note)}</p>
              {tooLight(l, native) && (
                <p className="mt-2 text-xs text-danger">
                  Чтобы посветлеть так сильно, обычно нужно 2-3 визита к мастеру: за один раз волосы испортятся.
                </p>
              )}
              {l.requested_mismatch === true && (
                <p className="mt-2 text-xs">
                  Это ваш запрос: по цветотипу оттенок может быть не самым выгодным.
                </p>
              )}
              <p className="mt-3 min-w-0 break-words hyphens-auto rounded-media border-2 border-ink bg-pop px-3 py-2">
                <b>Скажи мастеру:</b> {masterPhrase(l)}
              </p>
            </div>
          </article>
        );
      })}
    </section>
  );
}
