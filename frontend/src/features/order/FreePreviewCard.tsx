"use client";

import type { FreePreview } from "@/features/order/free-preview";
import { Palette } from "@/features/order/Palette";
import { cx, primaryButton } from "@/shared/ui/styles";

const FULL_INCLUDES = [
  "Все 8 образов на вашем фото без водяных знаков",
  "Оттенки волос, техника окрашивания и фраза «Скажи мастеру»",
  "Гайд по макияжу и рекомендации по одежде",
  "Готовый PDF на A4 на почту и в личный кабинет",
] as const;

type Props = {
  preview: FreePreview | null;
  loading: boolean;
  price: number;
  basePrice: number;
  promoCode: string | null;
  onUnlock: () => void;
};

export function FreePreviewCard({
  preview,
  loading,
  price,
  basePrice,
  promoCode,
  onUnlock,
}: Props) {
  const waiting =
    loading ||
    preview === null ||
    preview.status === "queued" ||
    preview.status === "running";

  if (waiting) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="rounded-card border-heavy border-ink bg-yellow/60 p-5 shadow-pop"
      >
        <p className="font-display text-section leading-heading">
          Готовим бесплатный мини-разбор…
        </p>
        <p className="mt-2 text-sm font-medium text-ink">
          Определяем форму лица, цветотип, подбираем палитру и рисуем ваш первый образ.
          Обычно это занимает 15–30 секунд.
        </p>
        <div className="mt-4 h-2.5 w-full overflow-hidden rounded-pill border-2 border-ink bg-card">
          <div className="h-full w-2/3 animate-pulse bg-accent" />
        </div>
      </div>
    );
  }

  const result = preview.result;
  if (preview.status !== "succeeded" || !result) {
    return null;
  }

  const look = result.look;
  const lookMeta = [look?.cut_name, look?.shade_name, look?.technique_name]
    .filter(Boolean)
    .join(" · ");

  return (
    <div className="space-y-5">
      <div className="inline-flex items-center gap-2 rounded-pill border-heavy border-ink bg-mint px-3.5 py-1 text-xs font-extrabold uppercase tracking-wide">
        Бесплатный мини-разбор готов
      </div>

      <div className="grid gap-5 md:grid-cols-2 md:items-start">
        {result.image_url && (
          <figure className="overflow-hidden rounded-card border-heavy border-ink bg-card shadow-pop">
            <img
              src={result.image_url}
              alt="Пример образа на вашем фото с водяным знаком"
              className="aspect-portrait w-full object-cover"
            />
            {lookMeta && (
              <figcaption className="border-t-2 border-ink bg-card px-4 py-3 text-sm font-semibold">
                <p className="font-extrabold">{look?.cut_name}</p>
                {(look?.shade_name || look?.technique_name) && (
                  <p className="mt-0.5 text-xs font-medium text-muted">
                    {[look?.shade_name, look?.technique_name].filter(Boolean).join(" · ")}
                  </p>
                )}
                {look?.cut_description && (
                  <p className="mt-1.5 text-xs font-medium text-ink/85">
                    {look.cut_description}
                  </p>
                )}
              </figcaption>
            )}
          </figure>
        )}

        <div className="space-y-4">
          <div className="rounded-card border-heavy border-ink bg-peach/65 p-4 shadow-pop">
            <p className="text-xs font-extrabold uppercase tracking-wide text-muted">
              Форма лица
            </p>
            <p className="mt-1 font-display text-section leading-heading">
              {result.face_shape_name}
            </p>
            {result.face_shape_note && (
              <p className="mt-1.5 text-sm font-medium">{result.face_shape_note}</p>
            )}
          </div>

          <div className="rounded-card border-heavy border-ink bg-sky/55 p-4 shadow-pop">
            <p className="text-xs font-extrabold uppercase tracking-wide text-muted">
              Цветотип
            </p>
            <p className="mt-1 font-display text-section leading-heading">
              {result.color_type_name}
            </p>
            {result.color_type_signs && (
              <p className="mt-1.5 text-sm font-medium">{result.color_type_signs}</p>
            )}
            {result.palette.length > 0 && (
              <Palette label="Ваша палитра одежды" colors={result.palette} small />
            )}
          </div>

          {result.summary && (
            <p className="rounded-card border-2 border-ink/25 bg-card p-3.5 text-sm font-medium">
              {result.summary}
            </p>
          )}
        </div>
      </div>

      <div className="rounded-card border-heavy border-ink bg-yellow p-5 shadow-pop">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="font-display text-section leading-heading">
            Откройте полный разбор
          </p>
          <span className="rounded-pill border-heavy border-ink bg-card px-3 py-0.5 text-sm font-extrabold">
            {promoCode && basePrice !== price ? (
              <>
                <s className="mr-1.5 font-medium opacity-65">{basePrice} ₽</s>
                {price} ₽
              </>
            ) : (
              <>{price} ₽</>
            )}
          </span>
        </div>
        {promoCode && basePrice !== price && (
          <p className="mt-1.5 text-xs font-bold">
            Промокод {promoCode} уже применён — скидка учтена.
          </p>
        )}
        <ul className="mt-3 space-y-1.5 text-sm font-semibold">
          {FULL_INCLUDES.map((item) => (
            <li key={item} className="flex items-start gap-2">
              <span aria-hidden className="mt-1.5 inline-block size-2 flex-none rounded-full bg-ink" />
              <span>{item}</span>
            </li>
          ))}
        </ul>
        <button
          type="button"
          onClick={onUnlock}
          className={cx(
            "mt-4 flex w-full items-center justify-between",
            primaryButton,
          )}
        >
          <span>Открыть полный разбор</span>
          <span className="shrink-0 whitespace-nowrap">
            {promoCode && basePrice !== price ? (
              <>
                <s className="mr-2 font-normal opacity-70">{basePrice} ₽</s>
                {price} ₽
              </>
            ) : (
              <>{price} ₽</>
            )}
          </span>
        </button>
      </div>
    </div>
  );
}
