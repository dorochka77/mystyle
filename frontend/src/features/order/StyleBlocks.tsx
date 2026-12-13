"use client";

/** Образы и гайд по макияжу в разборе. Рисунки те же, что в PDF (backend pdf_style.py). */
import { useState } from "react";

import faceSketch from "./face-sketch.json";

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (typeof v === "object" && v !== null ? (v as Obj) : {});
const list = (v: unknown): Obj[] => (Array.isArray(v) ? v.map(obj) : []);
const text = (v: unknown): string => (typeof v === "string" ? v : "");
const hex = (v: unknown): string => {
  const s = text(v);
  return /^#[0-9a-fA-F]{6}$/.test(s) ? s : "silver";
};

const INK = "currentColor";

const GARMENT: Record<string, string> = {
  top: "M30 14 L42 10 Q50 18 58 10 L70 14 L90 32 L80 44 L72 38 L72 90 L28 90 L28 38 L20 44 L10 32 Z",
  shirt: "M30 12 L44 8 L50 20 L56 8 L70 12 L88 40 L78 46 L72 36 L72 92 L28 92 L28 36 L22 46 L12 40 Z",
  jacket: "M28 10 L44 8 L50 40 L56 8 L72 10 L90 30 L84 94 L60 94 L50 40 L40 94 L16 94 L10 30 Z",
  pants: "M28 6 H72 L78 94 H56 L50 34 L44 94 H22 Z",
  skirt: "M32 10 H68 L86 90 Q50 98 14 90 Z",
  dress: "M38 6 L44 6 Q50 14 56 6 L62 6 L64 30 L58 40 L84 94 H16 L42 40 L36 30 Z",
  shoes:
    "M10 62 Q12 44 26 46 L38 56 Q60 60 70 66 Q78 72 74 78 H12 Z M40 72 Q46 60 60 62 L72 70 Q92 74 90 84 H40 Z",
  bag: "M18 38 H82 V76 Q82 86 72 86 H28 Q18 86 18 76 Z",
  scarf:
    "M20 20 Q50 40 80 20 L74 34 Q50 52 26 34 Z M40 42 L34 90 H48 L52 46 M56 44 L62 86 H74 L64 40",
};

type Ell = { cx: number; cy: number; rx: number; ry: number; rot?: number };
type Zones = { brows: string[]; blush: Ell[]; light: Ell[]; shade: Ell[] };
type Face = {
  outline: string;
  hair: string;
  lips: string;
  nose: string;
  eyes: Ell[];
  badges: number[][];
  care_badges: number[][];
};
// Одно нейтральное лицо для всех форм, от формы зависят только зоны. Тот же файл рисует PDF (backend face-sketch.json), собирает docs/razbor/face-sketch/gen.py.
const FACE: Face = faceSketch.face;
const ZONES: Record<string, Zones> = faceSketch.shapes;
const zonesOf = (shape: string): Zones => ZONES[shape] ?? ZONES.oval!;
const tilt = (e: Ell) => (e.rot ? `rotate(${e.rot} ${e.cx} ${e.cy})` : undefined);

function Badges({ badges }: { badges: number[][] }) {
  return (
    <>
      {badges.map(([x = 0, y = 0], i) => (
        <g key={i}>
          <circle cx={x} cy={y} r="5.2" fill="#fff" fillOpacity=".92" stroke={INK} strokeWidth="1" />
          <text x={x} y={y + 2.6} textAnchor="middle" style={{ fontSize: 7.2, fontWeight: 700, fill: INK }}>
            {i + 1}
          </text>
        </g>
      ))}
    </>
  );
}

/** Закрытый глаз: мягкая дуга ресниц. */
function Lash({ e }: { e: Ell }) {
  return (
    <path
      d={`M${e.cx - e.rx} ${e.cy + 0.4} Q${e.cx} ${(e.cy - e.ry * 1.5).toFixed(1)} ${e.cx + e.rx} ${e.cy + 0.4}`}
      stroke={INK}
      strokeWidth="1.3"
      fill="none"
      strokeLinecap="round"
      opacity=".75"
    />
  );
}

function Garment({ kind, color }: { kind: string; color: string }) {
  return (
    <svg viewBox="0 0 100 100" aria-hidden className="w-full text-ink">
      {kind === "shirt" && <path d="M50 20 V92" stroke={INK} strokeWidth="2" />}
      {kind === "bag" && (
        <path d="M34 40 Q34 16 50 16 Q66 16 66 40" fill="none" stroke={INK} strokeWidth="3" />
      )}
      <path
        d={GARMENT[kind] ?? GARMENT.top}
        fill={color}
        stroke={INK}
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-6 break-inside-avoid rounded-card border-heavy border-ink bg-card p-5 shadow-pop">
      <h2 className="font-display text-section uppercase leading-heading">{title}</h2>
      {children}
    </section>
  );
}

export function Outfits({ outfits }: { outfits: unknown }) {
  const items = list(outfits);
  if (items.length === 0) return null;
  return (
    <Section title="Ваши образы">
      <p className="mt-2 text-sm text-muted">
        Три сочетания из вашей палитры. Это схема цветов: фасон выбирайте по форме лица и своему стилю.
      </p>
      <ul className="mt-4 grid gap-4 md:grid-cols-3">
        {items.map((o) => {
          const things = list(o.items);
          const colors = [...new Map(things.map((t) => [text(t.color), hex(t.hex)])).entries()];
          return (
            <li key={text(o.id)} className="min-w-0 break-inside-avoid rounded-media border-2 border-ink p-3">
              <span className="eyebrow">{text(o.occasion)}</span>
              <p className="mt-2 font-display font-extrabold">{text(o.title)}</p>
              <ul className="mt-2 grid grid-cols-3 gap-1 rounded-media border-2 border-ink bg-raised p-2">
                {things.map((t, i) => (
                  <li key={i} title={`${text(t.name)}: ${text(t.color)}`}>
                    <Garment kind={text(t.kind)} color={hex(t.hex)} />
                    <span className="sr-only">{`${text(t.name)}, ${text(t.color).toLowerCase()}`}</span>
                  </li>
                ))}
              </ul>
              <ul className="mt-3 space-y-1 text-xs" aria-label="Цвета образа">
                {colors.map(([name, c]) => (
                  <li key={name} className="flex items-center gap-2">
                    <span aria-hidden className="size-4 rounded-pill border-2 border-ink" style={{ backgroundColor: c }} />
                    {name}
                  </li>
                ))}
              </ul>
              <p className="mt-3 min-w-0 break-words hyphens-auto rounded-media border-2 border-ink bg-lilac p-3 text-sm">{text(o.why)}</p>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}

function FaceSketch({ shape, shades }: { shape: string; shades: Obj[] }) {
  const pick = (zone: string, i = 0) => {
    const cols = list(shades.find((z) => text(z.id) === zone)?.colors);
    const c = cols[Math.min(i, cols.length - 1)];
    return c ? hex(c.hex) : "silver";
  };
  const z = zonesOf(shape);
  return (
    <svg viewBox="0 0 120 150" aria-hidden className="w-36 flex-none text-ink">
      <defs>
        <clipPath id="mk-face-clip">
          <path d={FACE.outline} />
        </clipPath>
        <filter id="mk-soft" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="1.7" />
        </filter>
        <filter id="mk-softer" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="2.4" />
        </filter>
      </defs>
      <path d={FACE.outline} fill={pick("base")} stroke={INK} strokeWidth="2" strokeLinejoin="round" />
      <g clipPath="url(#mk-face-clip)">
        <g filter="url(#mk-soft)">
          {z.shade.map((e, i) => (
            <ellipse key={i} cx={e.cx} cy={e.cy} rx={e.rx} ry={e.ry} fill="var(--color-care-brow)" opacity=".5" transform={tilt(e)} />
          ))}
          {z.light.map((e, i) => (
            <ellipse key={i} cx={e.cx} cy={e.cy} rx={e.rx} ry={e.ry} fill="#fff" opacity=".85" transform={tilt(e)} />
          ))}
        </g>
        {z.blush.map((e, i) => (
          <ellipse key={i} cx={e.cx} cy={e.cy} rx={e.rx} ry={e.ry} fill={pick("blush")} opacity=".8" filter="url(#mk-softer)" transform={tilt(e)} />
        ))}
        {FACE.eyes.map((e, i) => (
          <ellipse key={i} cx={e.cx} cy={e.cy} rx={e.rx} ry={e.ry} fill={pick("eyes")} opacity=".45" filter="url(#mk-soft)" />
        ))}
      </g>
      {z.brows.map((d, i) => (
        <path key={i} d={d} stroke={pick("brows")} strokeWidth="3.2" fill="none" strokeLinecap="round" />
      ))}
      {FACE.eyes.map((e, i) => (
        <Lash key={i} e={e} />
      ))}
      <path d={FACE.nose} fill="none" stroke={INK} strokeWidth="1.1" strokeLinecap="round" opacity=".45" />
      <path d={FACE.lips} fill={pick("lips")} stroke={INK} strokeWidth="1" strokeLinejoin="round" opacity=".95" />
      <Badges badges={FACE.badges} />
    </svg>
  );
}

export function Makeup({
  makeup,
  faceShape,
  mapSrc,
}: {
  makeup: unknown;
  faceShape: unknown;
  /** Карта макияжа на лучшем образе клиента; нет или не загрузилась: схема лица. */
  mapSrc?: string;
}) {
  const [mapFailed, setMapFailed] = useState(false);
  const showMap = Boolean(mapSrc) && !mapFailed;
  const mk = obj(makeup);
  const shades = list(mk.shades);
  if (shades.length === 0) return null;
  const face = obj(faceShape);
  return (
    <Section title="Гайд по макияжу">
      <div className="mt-3 grid gap-6 md:grid-cols-2">
        <div>
          <h3 className="font-display font-extrabold">Ваши оттенки</h3>
          <ul>
            {shades.map((z) => (
              <li key={text(z.id)} className="flex items-center justify-between gap-3 border-b-2 border-dashed border-ink/20 py-2">
                <div>
                  <p className="font-semibold">{text(z.name)}</p>
                  <p className="text-xs text-muted">{text(z.note)}</p>
                </div>
                <ul className="flex flex-none gap-1" aria-label={text(z.name)}>
                  {list(z.colors).map((c, i) => (
                    <li key={i} title={text(c.name)} className="size-7 rounded-pill border-2 border-ink" style={{ backgroundColor: hex(c.hex) }}>
                      <span className="sr-only">{text(c.name)}</span>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="font-display font-extrabold">Куда наносить</h3>
          <p className="mt-1 text-sm text-muted">
            Форма лица: {text(face.name).toLowerCase()}. {text(mk.goal)}
          </p>
          <div className={showMap ? "mt-3 space-y-3" : "mt-3 flex items-start gap-3"}>
            {showMap ? (
              // eslint-disable-next-line @next/next/no-img-element -- приватная картинка с API, без оптимизатора Next
              <img
                src={mapSrc}
                alt="Карта макияжа на вашем образе"
                width={960}
                height={1200}
                className="block w-full max-w-xs rounded-media border-2 border-ink bg-media"
                onError={() => setMapFailed(true)}
              />
            ) : (
              <FaceSketch shape={text(face.id)} shades={shades} />
            )}
            <ol className="space-y-1 text-sm">
              {list(mk.placement).map((p, i) => (
                <li key={i}>
                  <b>{`${i + 1}. ${text(p.name)}:`}</b> {text(p.text)}
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
      <ul className="mt-5 grid gap-4 md:grid-cols-3">
        {list(mk.looks).map((lk) => (
          <li key={text(lk.id)} className="min-w-0 break-inside-avoid rounded-media border-2 border-ink p-3">
            <p className="font-display font-extrabold">{text(lk.title)}</p>
            <ol className="mt-2 min-w-0 list-decimal space-y-1 break-words hyphens-auto pl-5 text-sm">
              {(Array.isArray(lk.steps) ? lk.steps : []).map((s, i) => (
                <li key={i}>{text(s)}</li>
              ))}
            </ol>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-muted">
        Оттенки ориентировочные: на экране цвет может отличаться, подбирайте вживую при дневном свете.
      </p>
    </Section>
  );
}

function CareFace() {
  
  return (
    <svg viewBox="0 0 120 150" aria-hidden className="w-36 flex-none text-ink">
      <path d={FACE.outline} fill="var(--color-care-skin)" stroke={INK} strokeWidth="2" strokeLinejoin="round" />
      <path d={FACE.hair} fill="var(--color-care-hair)" stroke={INK} strokeWidth="1.6" strokeLinejoin="round" />
      {zonesOf("oval").brows.map((d, i) => (
        <path key={i} d={d} stroke="var(--color-care-brow)" strokeWidth="3.2" fill="none" strokeLinecap="round" />
      ))}
      {FACE.eyes.map((e, i) => (
        <Lash key={i} e={e} />
      ))}
      <path d={FACE.nose} fill="none" stroke="var(--color-care-nose)" strokeWidth="1.1" strokeLinecap="round" opacity=".7" />
      <path d={FACE.lips} fill="var(--color-care-lips)" fillOpacity=".55" stroke="var(--color-care-lips)" strokeWidth="1" strokeLinejoin="round" />
      <Badges badges={FACE.care_badges} />
    </svg>
  );
}

export function Care({ care, faceShape }: { care: unknown; faceShape: unknown }) {
  const data = obj(care);
  const steps = list(data.steps);
  if (steps.length === 0) return null;
  const face = obj(faceShape);
  return (
    <Section title="Уход за лицом">
      <div className="mt-3 grid gap-6 md:grid-cols-2">
        <div>
          <h3 className="font-display font-extrabold">Ваши шаги</h3>
          <ul>
            {steps.map((z) => (
              <li key={text(z.id)} className="border-b-2 border-dashed border-ink/20 py-2">
                <p className="font-semibold">{text(z.name)}</p>
                <p className="text-xs text-muted">{text(z.note)}</p>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="font-display font-extrabold">Зоны ухода</h3>
          <p className="mt-1 text-sm text-muted">
            Форма лица: {text(face.name).toLowerCase()}. {text(data.goal)}
          </p>
          <div className="mt-3 flex items-start gap-3">
            <CareFace />
            <ol className="space-y-1 text-sm">
              {list(data.placement).map((p, i) => (
                <li key={i}>
                  <b>{`${i + 1}. ${text(p.name)}:`}</b> {text(p.text)}
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
      <ul className="mt-5 grid gap-4 md:grid-cols-3">
        {list(data.routines).map((lk) => (
          <li key={text(lk.id)} className="min-w-0 break-inside-avoid rounded-media border-2 border-ink p-3">
            <p className="font-display font-extrabold">{text(lk.title)}</p>
            <ol className="mt-2 min-w-0 list-decimal space-y-1 break-words hyphens-auto pl-5 text-sm">
              {(Array.isArray(lk.steps) ? lk.steps : []).map((step, i) => (
                <li key={i}>{text(step)}</li>
              ))}
            </ol>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-muted">Рекомендации по уходу, не назначение врача.</p>
    </Section>
  );
}
