"use client";
import { useCallback, useEffect, useRef, useState, type SyntheticEvent } from "react";

export type Slide = { key: string; src: string; title: string; alt?: string; note?: string; badge?: string; busy?: boolean };

/** На слабой мобильной сети картинка иногда не догружается: пробуем ещё раз, один раз. */
function retryOnce(e: SyntheticEvent<HTMLImageElement>) {
  const img = e.currentTarget;
  if (img.dataset.retried) return;
  img.dataset.retried = "1";
  img.src = `${img.src}${img.src.includes("?") ? "&" : "?"}r=1`;
}

/** Номер слайда по прокрутке ленты во весь экран: ширина у всех слайдов одна. */
function activeIndex(track: HTMLElement): number {
  const first = track.firstElementChild as HTMLElement | null;
  if (!first) return 0;
  const step = first.offsetWidth + 12;
  return Math.max(0, Math.round(track.scrollLeft / step));
}

function scrollToSlide(track: HTMLElement | null, i: number, smooth = true) {
  const el = track?.children[i] as HTMLElement | undefined;
  if (!track || !el) return;
  const left = el.offsetLeft - parseFloat(getComputedStyle(track).paddingLeft || "0");
  track.scrollTo?.({ left, behavior: smooth ? "smooth" : "auto" });
}

/** Во весь экран: лента со свайпом, стрелки влево/вправо, клавиатура (ArrowLeft/ArrowRight/Esc). */
function Fullscreen({ slides, start, onClose }: { slides: Slide[]; start: number; onClose: () => void }) {
  const track = useRef<HTMLUListElement>(null);
  const [i, setI] = useState(start);

  const goTo = useCallback(
    (next: number) => {
      const clamped = Math.max(0, Math.min(slides.length - 1, next));
      setI(clamped);
      scrollToSlide(track.current, clamped);
    },
    [slides.length],
  );

  useEffect(() => {
    scrollToSlide(track.current, start, false);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowRight") setI((cur) => {
        const next = Math.min(slides.length - 1, cur + 1);
        scrollToSlide(track.current, next);
        return next;
      });
      if (e.key === "ArrowLeft") setI((cur) => {
        const next = Math.max(0, cur - 1);
        scrollToSlide(track.current, next);
        return next;
      });
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [start, onClose, slides.length]);

  const s = slides[i];
  const hasMany = slides.length > 1;
  return (
    <div role="dialog" aria-modal="true" aria-label="Образы во весь экран" className="fixed inset-0 z-60 flex flex-col bg-ink print:hidden">
      <div className="flex items-center justify-between px-4 pb-2 pt-4 text-paper">
        <span className="text-sm font-bold">
          {i + 1} / {slides.length}
        </span>
        <button
          type="button"
          onClick={onClose}
          aria-label="Закрыть"
          className="grid size-11 place-items-center rounded-pill border-2 border-paper text-xl font-bold"
        >
          ✕
        </button>
      </div>
      <div className="relative flex min-h-0 flex-1 items-center">
        {hasMany && (
          <button
            type="button"
            onClick={() => goTo(i - 1)}
            disabled={i === 0}
            aria-label="Предыдущий образ"
            className="absolute left-3 z-10 grid size-11 place-items-center rounded-pill border-2 border-paper bg-ink/80 text-xl font-bold text-paper transition disabled:cursor-not-allowed disabled:opacity-30"
          >
            ‹
          </button>
        )}
        <ul
          ref={track}
          onScroll={(e) => setI(activeIndex(e.currentTarget))}
          className="relative flex h-full min-h-0 w-full flex-1 snap-x snap-mandatory gap-3 overflow-x-auto overscroll-x-contain"
        >
          {slides.map((sl) => (
            <li key={sl.key} className="flex w-full shrink-0 snap-start items-center justify-center">
              {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
              <img src={sl.src} alt={sl.title} onError={retryOnce} className="max-h-full max-w-full object-contain" />
            </li>
          ))}
        </ul>
        {hasMany && (
          <button
            type="button"
            onClick={() => goTo(i + 1)}
            disabled={i === slides.length - 1}
            aria-label="Следующий образ"
            className="absolute right-3 z-10 grid size-11 place-items-center rounded-pill border-2 border-paper bg-ink/80 text-xl font-bold text-paper transition disabled:cursor-not-allowed disabled:opacity-30"
          >
            ›
          </button>
        )}
      </div>
      <p className="px-4 pb-6 pt-3 text-center text-sm font-bold text-paper">{s?.title}</p>
    </div>
  );
}

/** Галерея образов: сетка по 2 в ряд, нечётный последний образ по центру; по тапу во весь экран. */
export function Gallery({ slides }: { slides: Slide[] }) {
  const [open, setOpen] = useState<{ list: Slide[]; start: number } | null>(null);
  if (slides.length === 0) return null;
  return (
    <section className="mt-5 print:hidden" aria-label="Галерея образов">
      <ul className="flex flex-wrap justify-center gap-3 md:gap-4">
        {slides.map((sl, k) => (
          <li key={sl.key} className="w-[calc((100%-0.75rem)/2)] min-w-0 md:w-[calc((100%-1rem)/2)]">
            <button
              type="button"
              onClick={() => setOpen({ list: slides, start: k })}
              aria-label={`Открыть во весь экран: ${sl.title}`}
              className="relative block w-full"
            >
              {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
              <img
                src={sl.src}
                alt={sl.alt ?? sl.title}
                onError={retryOnce}
                className={`aspect-portrait w-full rounded-media border-2 border-ink bg-media object-cover${sl.busy ? " opacity-45" : ""}`}
              />
              {sl.badge && !sl.busy && (
                <span className="absolute left-2 top-2 rounded-pill border-2 border-ink bg-pop px-2.5 py-0.5 text-xs font-extrabold uppercase text-on-accent shadow-pop">
                  {sl.badge}
                </span>
              )}
              {sl.busy && (
                <span aria-hidden className="absolute inset-0 grid place-items-center">
                  <span className="size-10 animate-spin rounded-pill border-4 border-ink border-t-transparent" />
                </span>
              )}
            </button>
            <p className="mt-2 text-center font-display text-sm leading-heading md:text-lg">{sl.title}</p>
            {sl.note && <p className="mt-0.5 text-center text-xs text-muted md:text-sm">{sl.note}</p>}
          </li>
        ))}
      </ul>
      <p className="mt-3 text-center text-xs text-muted">Тапни по образу, чтобы открыть во весь экран</p>
      {open && <Fullscreen slides={open.list} start={open.start} onClose={() => setOpen(null)} />}
    </section>
  );
}
