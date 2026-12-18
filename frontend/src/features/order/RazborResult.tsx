"use client";
import { useState } from "react";
import { pdfVersion, razborImageUrl, razborPdfUrl, regenerateImage, type Razbor } from "@/features/order/razbor";
import { PdfButton } from "@/features/order/PdfButton";
import { ShareStoryButton } from "@/features/order/ShareStoryButton";
import { Looks } from "@/features/order/Looks";
import { Gallery, type Slide } from "@/features/order/Gallery";
import { ColorsOffer } from "@/features/order/ColorsOffer";
import { Palette } from "@/features/order/Palette";
import { Care, Makeup, Outfits } from "@/features/order/StyleBlocks";

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (typeof v === "object" && v !== null ? (v as Obj) : {});
const list = (v: unknown): Obj[] => (Array.isArray(v) ? v.map(obj) : []);
const text = (v: unknown): string => (typeof v === "string" ? v : "");
const techName = (c: Obj): string => text(obj(c.technique).name);
const techNote = (c: Obj): string => text(obj(c.technique).note);
const strings = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];

function Picture({ orderId, variant, variants, alt }: {
  orderId: string;
  variant: string;
  variants: string[];
  alt: string;
}) {
  if (!variants.includes(variant)) return null;
  return (
    // eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie
    <img
      src={razborImageUrl(orderId, variant)}
      alt={alt}
      className="aspect-portrait w-full rounded-media bg-media object-cover"
    />
  );
}

/** Картинка «стрижка в оттенке»: ключ как у бэкенда, look_{стрижка}__{оттенок}. */
const lookVariant = (cut: Obj, shade: Obj) => `look_${text(cut.id)}__${text(shade.id)}`;

/** Теория под спойлером: на телефоне сначала вывод, объяснение по желанию. */
function Why({ children }: { children: React.ReactNode }) {
  return (
    <details className="group mt-4 text-sm">
      <summary className="mx-auto flex w-fit cursor-pointer list-none items-center gap-2 rounded-pill border-2 border-ink px-4 py-1.5 font-bold print:hidden">
        Почему так?
        <span aria-hidden className="text-xs transition-transform group-open:rotate-180">▾</span>
      </summary>
      <div className="mt-2 space-y-2 text-muted">{children}</div>
    </details>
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

/** Готовый разбор: форма лица, цветотип, стрижки, оттенки, одежда. Печатается на A4 как PDF. */
export function RazborResult({ orderId, razbor, onChanged }: {
  orderId: string;
  razbor: Razbor;
  onChanged?: () => void;
}) {
  const [asking, setAsking] = useState<string | null>(null);
  const [regenError, setRegenError] = useState<{ variant: string; message: string } | null>(null);
  const regenerate = async (variant: string) => {
    setAsking(variant);
    setRegenError(null);
    const res = await regenerateImage(orderId, variant);
    setAsking(null);
    if (!res.ok && res.code !== "regen_running" && res.code !== "regen_limit") {
      setRegenError({ variant, message: "Не получилось запустить, попробуй ещё раз." });
    }
    onChanged?.();
  };
  const r = obj(razbor.report);
  const face = obj(r.face_shape);
  const color = obj(r.color_type);
  const palette = list(color.palette);
  const clothing = obj(r.clothing);
  const v = razbor.image_variants;
  const looks = list(r.looks);
  const studio = looks.length > 0;
  const cuts = list(r.haircuts);
  const reasons = Object.fromEntries(cuts.map((c) => [text(c.id), text(c.reason)]));
  const avoidColors = Array.isArray(color.avoid)
    ? color.avoid.map((x) => (typeof x === "string" ? x : text(obj(x).name_ru))).filter(Boolean)
    : [];
  const swatch = (x: Record<string, unknown>) => ({ name: text(x.name_ru).toLowerCase(), hex: text(x.hex) });
  const swatches = palette.map(swatch).filter((c) => c.hex).slice(0, 12);
  const avoidSwatches = (Array.isArray(color.avoid) ? color.avoid : [])
    .filter((x) => typeof x !== "string")
    .map((x) => swatch(obj(x)))
    .filter((c) => c.hex)
    .slice(0, 4);
  const beards = list(r.beards);
  const shades = list(r.hair_colors);
  const avoidCuts = list(r.haircuts_avoid);
  const necklines = strings(clothing.necklines);
  const earrings = strings(clothing.earrings);
  const accessories = strings(clothing.accessories);
  const glasses = strings(clothing.glasses);
  const male = text(r.gender) === "male";
  const versions = razbor.image_versions ?? {};
  const pdfHref = razborPdfUrl(orderId, pdfVersion(versions));
  const busy = [...(razbor.regenerating ?? []), ...(asking ? [asking] : [])];
  const slides: Slide[] = looks
    .filter((l) => v.includes(text(l.key)))
    .map((l, i) => ({
      key: text(l.key),
      alt: `Образ ${i + 1}`,
      badge: l.requested === true ? "запрос" : undefined,
      src: razborImageUrl(orderId, text(l.key), versions[text(l.key)]),
      title: [text(obj(l.shade).name), text(obj(l.cut).name)].filter(Boolean).join(", "),
      note: text(obj(l.technique).name),
      busy: busy.includes(text(l.key)),
    }));

  return (
    <article className="mt-5 razbor-print">
      <h2 className="font-display text-title uppercase leading-heading">Твой разбор <span className="rounded-media bg-pop px-2 box-decoration-clone">готов</span></h2>
      {text(r.summary) && <p className="mt-2 text-base text-muted">{text(r.summary)}</p>}
      {!studio && <PdfButton href={pdfHref} />}

      {studio && <Gallery slides={slides} />}
      {studio && slides.length > 0 && (
        <div className="mt-4 print:hidden">
          <ShareStoryButton
            images={slides.slice(0, 4).map((s) => s.src)}
            faceShapeName={text(face.name)}
            colorTypeName={text(color.name)}
            palette={swatches}
            badge={slides.length >= 4 ? "Мои образы" : slides[0]?.title}
            label="Карточка 9:16 для сторис"
          />
        </div>
      )}
      {studio && (
        <ColorsOffer
          orderId={orderId}
          looks={looks}
          variants={v}
          versions={versions}
          sets={razbor.color_sets ?? []}
          price={razbor.colors_price_rub ?? 0}
          onChanged={onChanged}
        />
      )}

      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <section className="break-inside-avoid rounded-card border-heavy border-ink bg-card p-5 shadow-pop">
          <p className="text-xs font-bold uppercase tracking-wide text-muted">Форма лица</p>
          <h2 className="mt-1 font-display text-section uppercase leading-heading">{text(face.name)}</h2>
          {text(face.hair_rule) && <p className="mt-2 text-sm">{text(face.hair_rule)}</p>}
          {(text(face.signs) || text(face.note)) && (
            <Why>
              {text(face.signs) && <p>{text(face.signs)}</p>}
              {text(face.note) && <p>{text(face.note)}</p>}
            </Why>
          )}
        </section>

        <section className="break-inside-avoid rounded-card border-heavy border-ink bg-card p-5 shadow-pop">
          <p className="text-xs font-bold uppercase tracking-wide text-muted">Твои цвета</p>
          <h2 className="mt-1 font-display text-section uppercase leading-heading">{text(color.name)}</h2>
          {color.light_warning === true && (
            <p className="mt-2 rounded-media border-2 border-ink bg-yellow px-3 py-2 text-sm">
              Свет на фото цветной, поэтому цветотип может быть неточным.
            </p>
          )}
          {swatches.length > 0 && <Palette label="Тебе идут" colors={swatches} />}
          {avoidSwatches.length > 0 && <Palette label="Не у лица" colors={avoidSwatches} small />}
          {avoidSwatches.length === 0 && avoidColors.length > 0 && (
            <p className="mt-3 text-sm">Лучше обойти: {avoidColors.join(", ").toLowerCase()}.</p>
          )}
          {(text(color.signs) || palette.length > 0 || text(color.metals) || (!male && text(color.makeup))) && (
            <Why>
              {text(color.signs) && <p>{text(color.signs)}</p>}
              {swatches.length === 0 && palette.length > 0 && <p>Палитра: {palette.map((c) => text(c.name_ru)).filter(Boolean).join(", ").toLowerCase()}.</p>}
              {avoidSwatches.length + avoidColors.length > 0 && (
                <p>Цвета «не у лица» не запрещены: носи их ниже, в брюках{male ? "" : ", юбке"} или сумке, а у лица держи свои.</p>
              )}
              {text(color.metals) && <p>Металлы: {text(color.metals)}</p>}
              {!male && text(color.makeup) && <p>Макияж: {text(color.makeup)}</p>}
            </Why>
          )}
        </section>
      </div>

      {studio && (
        <Looks
          orderId={orderId}
          looks={looks}
          variants={v}
          native={r.hair_level}
          reasons={reasons}
          versions={versions}
          regen={{
            left: razbor.regenerations_left ?? 0,
            busy,
            error: regenError,
            onRegenerate: (variant) => void regenerate(variant),
          }}
        />
      )}

      {!studio && cuts.length > 0 && (
        <Section title="Стрижки, которые вам подойдут">
          <ul className="mt-4 grid grid-cols-2 gap-4">
            {cuts.map((c) => (
              <li key={text(c.id)} className="break-inside-avoid">
                <Picture orderId={orderId} variant={`cut_${text(c.id)}`} variants={v} alt={text(c.name)} />
                <p className="mt-2 font-semibold">{text(c.name)}</p>
                <p className="text-sm text-muted">{text(c.reason)}</p>
              </li>
            ))}
          </ul>
          {avoidCuts.length > 0 && (
            <p className="mt-4 text-sm text-muted">
              Лучше не делать: {avoidCuts.map((c) => text(c.name)).join(", ")}.
            </p>
          )}
        </Section>
      )}

      {beards.length > 0 && (
        <Section title="Борода и усы">
          <ul className="mt-4 grid grid-cols-2 gap-4">
            {beards.map((c) => (
              <li key={text(c.id)} className="break-inside-avoid">
                <Picture orderId={orderId} variant={`beard_${text(c.id)}`} variants={v} alt={text(c.name)} />
                <p className="mt-2 font-semibold">{text(c.name)}</p>
                <p className="text-sm text-muted">{text(c.reason)}</p>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {!studio && shades.length > 0 && (
        <Section title="Стрижки в ваших оттенках">
          {shades.map((c) => (
            <div key={text(c.id)} className="mt-5 break-inside-avoid">
              <p className="flex items-center gap-2 font-semibold">
                <span
                  aria-hidden
                  className="size-5 rounded-pill border-2 border-ink"
                  style={{ backgroundColor: text(c.hex) }}
                />
                {text(c.name)}
              </p>
              {techName(c) && (
                <p className="mt-1 text-sm">
                  <span className="rounded-media bg-pop px-1.5 font-semibold">{techName(c)}</span>
                  {techNote(c) && <span className="text-muted"> {techNote(c)}</span>}
                </p>
              )}
              {text(c.reason) && <p className="text-sm text-muted">{text(c.reason)}</p>}
              <Picture orderId={orderId} variant={`color_${text(c.id)}`} variants={v} alt={text(c.name)} />
              <ul className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                {cuts
                  .filter((h) => v.includes(lookVariant(h, c)))
                  .map((h) => (
                    <li key={text(h.id)}>
                      <Picture
                        orderId={orderId}
                        variant={lookVariant(h, c)}
                        variants={v}
                        alt={`${text(h.name)}, ${text(c.name)}`}
                      />
                      <p className="mt-1 text-xs">{text(h.name)}</p>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </Section>
      )}

      {!studio && <Outfits outfits={r.outfits} />}
      <Makeup
        makeup={r.makeup}
        faceShape={r.face_shape}
        mapSrc={v.includes("makeup_map") ? razborImageUrl(orderId, "makeup_map", versions.makeup_map) : undefined}
      />
      <Care care={r.care} faceShape={r.face_shape} />

      {(necklines.length > 0 || earrings.length > 0 || accessories.length > 0 || glasses.length > 0) && (
        <Section title="Одежда и аксессуары">
          <dl className="mt-3 space-y-2 text-sm">
            {necklines.length > 0 && (
              <div><dt className="inline font-semibold">Вырез: </dt><dd className="inline">{necklines.join(", ")}</dd></div>
            )}
            {earrings.length > 0 && (
              <div><dt className="inline font-semibold">Серьги: </dt><dd className="inline">{earrings.join(", ")}</dd></div>
            )}
            {accessories.length > 0 && (
              <div><dt className="inline font-semibold">Аксессуары: </dt><dd className="inline">{accessories.join(", ")}</dd></div>
            )}
            {glasses.length > 0 && (
              <div><dt className="inline font-semibold">Очки: </dt><dd className="inline">{glasses.join(", ")}</dd></div>
            )}
          </dl>
        </Section>
      )}

      {studio && (
        <section className="mt-8 rounded-card border-heavy border-ink bg-raised p-5 text-center shadow-pop print:hidden">
          <h2 className="font-display text-section uppercase leading-heading">Всё в одном файле</h2>
          <p className="mt-2 text-sm text-muted">PDF на A4: образы, фразы для мастера и твои цвета. Удобно показать в салоне.</p>
          <PdfButton href={pdfHref} />
        </section>
      )}
    </article>
  );
}
