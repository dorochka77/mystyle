"use client";

import { useEffect, useRef, useState } from "react";
import { trackFunnelStep } from "@/features/analytics/FunnelBeacon";
import { BeforeAfterImage } from "@/features/order/BeforeAfterImage";
import { limitMessage, type FreePreview } from "@/features/order/free-preview";
import { Palette } from "@/features/order/Palette";
import { ShareStoryButton } from "@/features/order/ShareStoryButton";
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
  "/sample/look-8.webp",
] as const;

const PDF_PREVIEWS = [
  {
    src: "/sample/pdf-preview-1.webp",
    title: "Сетка: сейчас + 8 образов",
    alt: "Пример первой страницы PDF-разбора: сетка сейчас и 8 образов",
  },
  {
    src: "/sample/pdf-preview-2.webp",
    title: "Разбор + фраза для мастера",
    alt: "Пример страницы PDF-разбора с описанием образов и блоком Скажи мастеру",
  },
] as const;

const FULL_REPORT_ITEMS = [
  {
    lead: "8 персональных образов",
    tail: "на вашем лице — стрижки, оттенки и техники окрашивания",
  },
  {
    lead: "Готовое ТЗ «Скажи мастеру»",
    tail: "к каждому образу — что именно показать и объяснить в салоне",
  },
  {
    lead: "Полная палитра одежды и цвета «осторожнее у лица»",
    tail: "под ваш цветотип",
  },
  {
    lead: "Разбор макияжа и ухода",
    tail: "с конкретными оттенками и акцентами",
  },
  {
    lead: "Журнальный PDF A4",
    tail: "придёт на почту и останется доступен в личном кабинете",
  },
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
  const viewedUrlRef = useRef<string | null>(null);
  const [zoomedPdf, setZoomedPdf] = useState<(typeof PDF_PREVIEWS)[number] | null>(
    null,
  );

  useEffect(() => {
    if (!zoomedPdf) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setZoomedPdf(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [zoomedPdf]);

  const waiting =
    loading ||
    preview === null ||
    preview.status === "queued" ||
    preview.status === "running";

  const result = preview?.result ?? null;
  const hasText = Boolean(
    result && (result.face_shape_name || result.color_type_name),
  );

  const handlePreviewImageLoad = () => {
    const url = result?.image_url;
    if (!url || viewedUrlRef.current === url) return;
    viewedUrlRef.current = url;
    void trackFunnelStep("free_preview_image_viewed");
  };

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
      <div className="space-y-4">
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
          <span>Открыть все 8 образов и PDF</span>
          <span className="shrink-0 whitespace-nowrap">{price} ₽</span>
        </button>
        <p className="text-center text-xs font-medium text-muted">
          Разовая оплата, СБП и карты РФ, без подписок
        </p>
      </div>
    );
  }

  if (
    !result ||
    (preview?.status !== "succeeded" && preview?.status !== "running")
  ) {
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
          <div className="border-t border-ink/20 px-5 py-5 sm:px-6">
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 sm:items-center sm:gap-6">
              <div className="mx-auto w-full max-w-preview sm:mx-0 sm:max-w-none">
                {result.image_url ? (
                  sourcePhotoUrl ? (
                    <BeforeAfterImage
                      beforeSrc={sourcePhotoUrl}
                      afterSrc={result.image_url}
                      afterAlt="Пример образа на вашем фото с водяным знаком"
                      className="waiting-phrase"
                      onAfterLoad={handlePreviewImageLoad}
                    />
                  ) : (
                    /* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */
                    <img
                      src={result.image_url}
                      alt="Пример образа на вашем фото с водяным знаком"
                      onLoad={handlePreviewImageLoad}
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

            {result.image_url && (
              <div className="mt-4 border-t border-ink/15 pt-4">
                <ShareStoryButton
                  images={[result.image_url]}
                  faceShapeName={result.face_shape_name}
                  colorTypeName={result.color_type_name}
                  palette={result.palette}
                  lookTitle={look?.cut_name || undefined}
                  badge="Образ 1 из 8"
                  label="Поделиться в сторис (9:16)"
                />
              </div>
            )}
          </div>
        )}

        {result.palette.length > 0 && (
          <div className="border-t border-ink/20 px-5 py-5 sm:px-6">
            <Palette label="Ваша палитра одежды" colors={result.palette} small />
          </div>
        )}

        <div className="border-t-2 border-ink bg-paper p-5 sm:p-6">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
              Примеры образов из полного разбора
            </p>
            <span className="text-xs font-bold text-muted">Ещё 7 образов</span>
          </div>

          <div className="relative mt-3">
            <div
              aria-hidden
              className="flex gap-2 overflow-x-auto pb-1 opacity-85 blur-[2px] select-none sm:grid sm:grid-cols-7 sm:overflow-visible sm:pb-0"
            >
              {TEASER_SAMPLES.map((src) => (
                /* eslint-disable-next-line @next/next/no-img-element -- локальные превью */
                <img
                  key={src}
                  src={src}
                  alt=""
                  className="aspect-photo w-20 shrink-0 rounded-media border-2 border-ink object-cover sm:w-full"
                />
              ))}
            </div>
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <span className="inline-flex items-center gap-2 rounded-pill border-heavy border-ink bg-yellow px-3.5 py-1.5 text-xs font-extrabold shadow-pop-sm sm:text-sm">
                <svg
                  viewBox="0 0 24 24"
                  aria-hidden
                  className="size-4 shrink-0 fill-none stroke-ink"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <rect x="5" y="11" width="14" height="10" rx="2.5" />
                  <path d="M8 11V7.5a4 4 0 0 1 8 0V11" />
                </svg>
                <span>Откроются на вашем фото в полном разборе</span>
              </span>
            </div>
          </div>

          <div className="mt-5 rounded-card border-2 border-ink/20 bg-card p-4 sm:p-5">
            <p className="font-display text-lead leading-heading">
              Что войдёт в ваш полный разбор
            </p>
            <ul className="mt-3 space-y-2 text-sm leading-snug">
              {FULL_REPORT_ITEMS.map((item) => (
                <li key={item.lead} className="flex items-start gap-2.5">
                  <span
                    aria-hidden
                    className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-pill border-2 border-ink bg-yellow text-xs font-extrabold"
                  >
                    ✓
                  </span>
                  <span>
                    <b className="font-bold text-ink">{item.lead}</b>{" "}
                    <span className="text-muted">— {item.tail}</span>
                  </span>
                </li>
              ))}
            </ul>

            <div className="mt-4">
              <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
                Так выглядят страницы PDF-отчёта
              </p>
              <div className="mt-2.5 grid grid-cols-2 gap-3">
                {PDF_PREVIEWS.map((page) => (
                  <button
                    key={page.src}
                    type="button"
                    onClick={() => setZoomedPdf(page)}
                    className="group flex flex-col overflow-hidden rounded-media border-2 border-ink bg-paper text-left shadow-pop-sm transition-transform hover:-translate-y-0.5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element -- локальные превью PDF */}
                    <img
                      src={page.src}
                      alt={page.alt}
                      loading="lazy"
                      className="aspect-photo w-full object-cover"
                    />
                    <span className="border-t border-ink/15 bg-raised px-2.5 py-1.5 text-xs font-bold text-ink group-hover:underline">
                      {page.title}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </article>

      <div>
        <button
          type="button"
          onClick={onUnlock}
          className={cx(
            "flex w-full items-center justify-between gap-3",
            primaryButton,
          )}
        >
          <span>Открыть все 8 образов и PDF</span>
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
        <p className="mt-2 text-center text-xs font-medium text-muted">
          Разовая оплата, СБП и карты РФ, без подписок
        </p>
      </div>

      {zoomedPdf && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={zoomedPdf.title}
          onClick={() => setZoomedPdf(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/75 p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="relative max-h-full w-full max-w-xl overflow-auto rounded-card border-heavy border-ink bg-paper p-3 shadow-pop"
          >
            <div className="mb-2 flex items-center justify-between gap-3 px-1">
              <p className="text-sm font-extrabold">{zoomedPdf.title}</p>
              <button
                type="button"
                onClick={() => setZoomedPdf(null)}
                className="rounded-pill border-2 border-ink bg-card px-3 py-1 text-xs font-extrabold"
              >
                Закрыть
              </button>
            </div>
            {/* eslint-disable-next-line @next/next/no-img-element -- увеличенный пример PDF */}
            <img
              src={zoomedPdf.src}
              alt={zoomedPdf.alt}
              className="w-full rounded-media border-2 border-ink"
            />
          </div>
        </div>
      )}
    </div>
  );
}
