"use client";

import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { cx } from "@/shared/ui/styles";

type Props = {
  beforeSrc: string;
  afterSrc: string;
  afterAlt: string;
  beforeAlt?: string;
  className?: string;
  onAfterLoad?: () => void;
};

const clamp = (n: number) => Math.max(0, Math.min(100, n));

/**
 * Интерактивное сравнение «До / После» на одном фото:
 * тянется пальцем или мышью, двигается стрелками и переключается одной кнопкой в углу.
 */
export function BeforeAfterImage({
  beforeSrc,
  afterSrc,
  afterAlt,
  beforeAlt = "Исходное фото до разбора",
  className,
  onAfterLoad,
}: Props) {
  const boxRef = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState(50);
  const [dragging, setDragging] = useState(false);

  const updateFromClientX = (clientX: number) => {
    const rect = boxRef.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0) return;
    setPosition(clamp(((clientX - rect.left) / rect.width) * 100));
  };

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    if ((e.target as HTMLElement | null)?.closest("button")) return;
    setDragging(true);
    e.currentTarget.setPointerCapture?.(e.pointerId);
    updateFromClientX(e.clientX);
  };

  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    updateFromClientX(e.clientX);
  };

  const endDrag = (e: PointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    setDragging(false);
    if (e.currentTarget.hasPointerCapture?.(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      setPosition((p) => clamp(p - 10));
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      setPosition((p) => clamp(p + 10));
    } else if (e.key === "Home") {
      e.preventDefault();
      setPosition(0);
    } else if (e.key === "End") {
      e.preventDefault();
      setPosition(100);
    }
  };

  const showingFullBefore = position >= 90;
  const toggleView = () => {
    setPosition(showingFullBefore ? 0 : 100);
  };

  return (
    <div
      ref={boxRef}
      role="slider"
      tabIndex={0}
      aria-label="Сравнение до и после"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(position)}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={endDrag}
      onPointerCancel={endDrag}
      onKeyDown={onKeyDown}
      className={cx(
        "relative aspect-photo w-full cursor-ew-resize touch-none select-none overflow-hidden rounded-media border-2 border-ink bg-media",
        className,
      )}
    >
      {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
      <img
        src={afterSrc}
        alt={afterAlt}
        draggable={false}
        onLoad={onAfterLoad}
        className="pointer-events-none h-full w-full object-cover"
      />
      {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
      <img
        src={beforeSrc}
        alt={beforeAlt}
        draggable={false}
        style={{ clipPath: `inset(0 ${100 - position}% 0 0)` }}
        className="pointer-events-none absolute inset-0 h-full w-full object-cover"
      />

      {/* Линия и ручка ползунка */}
      <div
        aria-hidden
        style={{ left: `${position}%` }}
        className="pointer-events-none absolute inset-y-0 -translate-x-1/2"
      >
        <div className="mx-auto h-full w-0.5 bg-ink" />
        <div className="absolute top-1/2 left-1/2 flex size-9 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-pill border-2 border-ink bg-yellow shadow-pop-sm">
          <svg
            viewBox="0 0 24 24"
            className="size-4 fill-none stroke-ink"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M9 7l-5 5 5 5" />
            <path d="M15 7l5 5-5 5" />
          </svg>
        </div>
      </div>

      {position > 14 && (
        <span className="pointer-events-none absolute top-2.5 left-2.5 rounded-pill border-2 border-ink bg-card px-2.5 py-0.5 text-xs font-extrabold text-ink">
          До
        </span>
      )}
      {position < 86 && (
        <span className="pointer-events-none absolute top-2.5 right-2.5 rounded-pill border-2 border-ink bg-yellow px-2.5 py-0.5 text-xs font-extrabold text-ink">
          После
        </span>
      )}

      <button
        type="button"
        onClick={toggleView}
        aria-pressed={showingFullBefore}
        aria-label={showingFullBefore ? "Показать образ после" : "Показать фото до"}
        className="absolute right-2.5 bottom-2.5 rounded-pill border-2 border-ink bg-card px-3 py-1 text-xs font-extrabold text-ink shadow-pop-sm transition-transform active:translate-y-0.5"
      >
        {showingFullBefore ? "После" : "До / После"}
      </button>
    </div>
  );
}
