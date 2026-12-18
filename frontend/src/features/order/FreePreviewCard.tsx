"use client";

import type { FreePreview } from "@/features/order/free-preview";
import { Palette } from "@/features/order/Palette";
import { cx, primaryButton } from "@/shared/ui/styles";

const TEASER_SAMPLES = [
  "/sample/look-2.webp",
  "/sample/look-3.webp",
  "/sample/look-4.webp",
  "/sample/look-5.webp",
  "/sample/look-6.webp",
  "/sample/look-7.webp",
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
        className="rounded-card border-heavy border-ink bg-raised p-5 shadow-pop"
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
  const shadeLine = [look?.shade_name, look?.technique_name]
    .filter(Boolean)
    .join(", ");

  return (
    <div className="space-y-5">
      <article className="overflow-hidden rounded-card border-heavy border-ink bg-card shadow-pop">
        <div className="border-b-2 border-ink bg-raised px-5 py-4">
          <p className="eyebrow">MyFace Style · бесплатный мини-разбор</p>
          <h2 className="mt-1.5 font-display text-title leading-heading">
            Ваш типаж
          </h2>
          <p className="mt-1 text-caption font-semibold text-muted">
            Разбор по одной фотографии · страница 1
          </p>
        </div>

        <div className="grid grid-cols-2 gap-4 p-5">
          <div>
            <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
              Форма лица
            </p>
            <p className="mt-1 font-display text-lead leading-heading">
              {result.face_shape_name}
            </p>
            {result.face_shape_note && (
              <p className="mt-1 text-xs font-medium leading-relaxed text-muted">
                {result.face_shape_note}
              </p>
            )}
          </div>
          <div>
            <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
              Цветотип
            </p>
            <p className="mt-1 font-display text-lead leading-heading">
              {result.color_type_name}
            </p>
            {result.color_type_signs && (
              <p className="mt-1 text-xs font-medium leading-relaxed text-muted">
                {result.color_type_signs}
              </p>
            )}
          </div>
        </div>

        {result.image_url && (
          <div className="grid grid-cols-2 items-center gap-4 border-t border-ink/20 p-5">
            <img
              src={result.image_url}
              alt="Пример образа на вашем фото с водяным знаком"
              className="aspect-photo w-full rounded-media border-2 border-ink object-cover"
            />
            <div className="min-w-0">
              <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
                Образ 1 из 8
              </p>
              {look?.cut_name && (
                <h3 className="mt-1 font-display text-control leading-snug">
                  {look.cut_name}
                </h3>
              )}
              {shadeLine && (
                <p className="mt-2 text-xs font-medium leading-relaxed text-ink">
                  Оттенок: {shadeLine}.
                </p>
              )}
              {look?.cut_description && (
                <p className="mt-2 text-xs font-medium leading-relaxed text-muted">
                  {look.cut_description}
                </p>
              )}
            </div>
          </div>
        )}

        {result.palette.length > 0 && (
          <div className="border-t border-ink/20 px-5 py-4">
            <Palette label="Ваша палитра одежды" colors={result.palette} small />
          </div>
        )}

        <div className="relative border-t-2 border-ink bg-paper p-5">
          <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
            Образы 2–8 · полный разбор
          </p>
          <div
            aria-hidden
            className="mt-3 grid grid-cols-3 gap-2 opacity-85 blur-sm select-none"
          >
            {TEASER_SAMPLES.map((src) => (
              <img
                key={src}
                src={src}
                alt=""
                className="aspect-photo w-full rounded-media border-2 border-ink object-cover"
              />
            ))}
          </div>
          <div className="pointer-events-none absolute inset-x-5 top-1/2 flex -translate-y-1/2 flex-col items-center text-center">
            <span className="grid size-13 place-items-center rounded-pill border-heavy border-ink bg-yellow shadow-pop-sm">
              <svg
                viewBox="0 0 24 24"
                aria-hidden
                className="size-6 fill-none stroke-ink"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <rect x="5" y="11" width="14" height="10" rx="2.5" />
                <path d="M8 11V7.5a4 4 0 0 1 8 0V11" />
              </svg>
            </span>
            <p className="mt-3 rounded-media bg-paper/90 px-3 py-1 text-sm font-extrabold">
              Ещё 7 образов, оттенки и PDF на A4
            </p>
          </div>
        </div>
      </article>

      <button
        type="button"
        onClick={onUnlock}
        className={cx(
          "flex w-full items-center justify-between gap-3",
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
  );
}
