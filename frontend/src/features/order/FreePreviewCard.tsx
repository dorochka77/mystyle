"use client";

import { BeforeAfterImage } from "@/features/order/BeforeAfterImage";
import { limitMessage, type FreePreview } from "@/features/order/free-preview";
import { ShareStoryButton } from "@/features/order/ShareStoryButton";
import { Palette } from "@/features/order/Palette";
import {
  PortraitPlaceholder,
  PREVIEW_ANALYSIS_PHRASES,
  PREVIEW_DRAW_PHRASES,
  ShimmerProgressBar,
  WaitingPhraseLine,
} from "@/features/order/WaitingMotion";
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
  sourcePhotoUrl?: string | null;
  onUnlock: () => void;
};

export function FreePreviewCard({
  preview,
  loading,
  price,
  basePrice,
  promoCode,
  sourcePhotoUrl,
  onUnlock,
}: Props) {
  const waiting =
    loading ||
    preview === null ||
    preview.status === "queued" ||
    preview.status === "running";

  const result = preview?.result ?? null;
  const hasText = Boolean(
    result && (result.face_shape_name || result.color_type_name),
  );

  // Начальное ожидание: пока текстовый анализ ещё не готов (~10 секунд).
  if (waiting && !hasText) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="rounded-card border-heavy border-ink bg-raised p-5 shadow-pop sm:p-6"
      >
        <div className="flex items-center gap-2.5">
          <span
            aria-hidden
            className="waiting-dot size-3 shrink-0 rounded-pill border-control border-ink bg-accent"
          />
          <p className="eyebrow">Бесплатный мини-разбор</p>
        </div>
        <p className="mt-2 font-display text-section leading-heading">
          Готовим ваш мини-разбор…
        </p>
        <div className="mt-3 rounded-media border-control border-ink bg-card px-3.5 py-2.5 text-sm shadow-pop-sm">
          <WaitingPhraseLine phrases={PREVIEW_ANALYSIS_PHRASES} />
        </div>
        <p className="mt-3 text-caption font-medium leading-relaxed text-muted">
          Сначала покажем форму лица, цветотип и палитру, а затем дорисуем ваш
          первый образ. Обычно это занимает 1–2 минуты.
        </p>
        <div className="mt-4">
          <ShimmerProgressBar />
        </div>
      </div>
    );
  }

  // Лимит или сбой мини-разбора: вместо пустоты — понятное сообщение и переход к полному разбору.
  if (preview?.status === "limited" || preview?.status === "failed") {
    const limited = preview.status === "limited";
    return (
      <div className="space-y-5">
        <div
          role="status"
          className="rounded-card border-heavy border-ink bg-raised p-5 shadow-pop sm:p-6"
        >
          <p className="eyebrow">Бесплатный мини-разбор</p>
          <p className="mt-2 font-display text-section leading-heading">
            {limited ? limitMessage(preview.limit_reason) : limitMessage(null)}
          </p>
        </div>
        <button
          type="button"
          onClick={onUnlock}
          className={cx(
            "flex w-full items-center justify-between gap-3",
            primaryButton,
          )}
        >
          <span>Открыть полный разбор</span>
          <span className="shrink-0 whitespace-nowrap">{price} ₽</span>
        </button>
      </div>
    );
  }

  if (!result || (preview?.status !== "succeeded" && preview?.status !== "running")) {
    return null;
  }

  const drawingImage = preview.status === "running" && !result.image_url;
  const look = result.look;
  const shadeLine = [look?.shade_name, look?.technique_name]
    .filter(Boolean)
    .join(", ");

  return (
    <div className="space-y-5">
      <article className="overflow-hidden rounded-card border-heavy border-ink bg-card shadow-pop">
        <div className="border-b-2 border-ink bg-raised px-5 py-4 sm:px-6">
          <p className="eyebrow">Бесплатный мини-разбор</p>
          <h2 className="mt-1.5 font-display text-title leading-heading">
            Ваш типаж
          </h2>
          <p className="mt-1 text-caption font-semibold text-muted">
            Разбор по одной фотографии, страница 1
          </p>
        </div>

        {/* На мобилке — 1 колонка с разделителем, чтобы длинные названия никогда не слипались; с sm — 2 колонки. */}
        <div className="grid grid-cols-1 divide-y divide-ink/15 px-5 py-5 sm:grid-cols-2 sm:divide-x sm:divide-y-0 sm:px-6">
          <div className="min-w-0 pb-4 sm:pr-6 sm:pb-0">
            <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
              Форма лица
            </p>
            <p className="mt-1.5 font-display text-lead leading-heading break-words">
              {result.face_shape_name}
            </p>
            {result.face_shape_note && (
              <p className="mt-2 text-caption font-medium leading-relaxed text-muted">
                {result.face_shape_note}
              </p>
            )}
          </div>
          <div className="min-w-0 pt-4 sm:pt-0 sm:pl-6">
            <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
              Цветотип
            </p>
            <p className="mt-1.5 font-display text-lead leading-heading break-words">
              {result.color_type_name}
            </p>
            {result.color_type_signs && (
              <p className="mt-2 text-caption font-medium leading-relaxed text-muted">
                {result.color_type_signs}
              </p>
            )}
          </div>
        </div>

        {(result.image_url || drawingImage) && (
          <div className="grid grid-cols-1 gap-5 border-t border-ink/20 px-5 py-5 sm:grid-cols-2 sm:items-center sm:gap-6 sm:px-6">
            <div className="mx-auto w-full max-w-preview sm:mx-0 sm:max-w-none">
              {result.image_url ? (
                sourcePhotoUrl ? (
                  <BeforeAfterImage
                    beforeSrc={sourcePhotoUrl}
                    afterSrc={result.image_url}
                    afterAlt="Пример образа на вашем фото с водяным знаком"
                    className="waiting-phrase"
                  />
                ) : (
                  /* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */
                  <img
                    src={result.image_url}
                    alt="Пример образа на вашем фото с водяным знаком"
                    className="waiting-phrase aspect-photo w-full rounded-media border-2 border-ink object-cover"
                  />
                )
              ) : (
                <PortraitPlaceholder phrases={PREVIEW_DRAW_PHRASES} />
              )}
            </div>
            <div className="min-w-0">
              <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
                Образ 1 из 8
              </p>
              {look?.cut_name && (
                <h3 className="mt-1.5 font-display text-lead leading-snug break-words sm:text-control">
                  {look.cut_name}
                </h3>
              )}
              {shadeLine && (
                <p className="mt-2 text-caption font-semibold leading-relaxed text-ink">
                  Оттенок: {shadeLine}.
                </p>
              )}
              {look?.cut_description && (
                <p className="mt-2 text-caption font-medium leading-relaxed text-muted">
                  {look.cut_description}
                </p>
              )}
              {drawingImage && (
                <div className="mt-4 space-y-2 rounded-media border-control border-ink/25 bg-raised/70 p-3">
                  <p className="text-xs font-semibold text-muted">
                    Дорисовываем первый образ на вашем фото — обычно около минуты.
                  </p>
                  <ShimmerProgressBar slim />
                </div>
              )}
            </div>
          </div>
        )}

        {result.palette.length > 0 && (
          <div className="border-t border-ink/20 px-5 py-5 sm:px-6">
            <Palette label="Ваша палитра одежды" colors={result.palette} small />
          </div>
        )}

        <div className="relative border-t-2 border-ink bg-paper p-5 sm:p-6">
          <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
            Образы 2–8 в полном разборе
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

      {result.image_url && (
        <ShareStoryButton
          images={[result.image_url]}
          faceShapeName={result.face_shape_name}
          colorTypeName={result.color_type_name}
          palette={result.palette}
          lookTitle={look?.cut_name || undefined}
          badge="Образ 1 из 8"
          label="Поделиться в сторис (9:16)"
        />
      )}
    </div>
  );
}
