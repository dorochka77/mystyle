"use client";
import { useEffect, useRef, useState, type SyntheticEvent } from "react";

export type Slide = { key: string; src: string; title: string; alt?: string; note?: string; badge?: string; busy?: boolean };

/** На слабой мобильной сети картинка иногда не догружается: пробуем ещё раз, один раз. */
function retryOnce(e: SyntheticEvent<HTMLImageElement>) {
  const img = e.currentTarget;
  if (img.dataset.retried) return;
  img.dataset.retried = "1";
  img.src = `${img.src}${img.src.includes("?") ? "&" : "?"}r=1`;
}

/** Номер слайда по прокрутке ленты: ширина у всех слайдов одна. */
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

/** Во весь экран: та же лента со свайпом, закрыть крестиком, Esc или кнопкой «назад» не ломаем. */
function Fullscreen({ slides, start, onClose }: { slides: Slide[]; start: number; onClose: () => void }) {
  const track = useRef<HTMLUListElement>(null);
  const [i, setI] = useState(start);
  useEffect(() => {
    scrollToSlide(track.current, start, false);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowRight") scrollToSlide(track.current, Math.min(slides.length - 1, activeIndex(track.current!) + 1));
      if (e.key === "ArrowLeft") scrollToSlide(track.current, Math.max(0, activeIndex(track.current!) - 1));
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [start, onClose, slides.length]);
  const s = slides[i];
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
      <ul
        ref={track}
        onScroll={(e) => setI(activeIndex(e.currentTarget))}
        className="relative flex min-h-0 flex-1 snap-x snap-mandatory gap-3 overflow-x-auto overscroll-x-contain"
      >
        {slides.map((sl) => (
          <li key={sl.key} className="flex w-full shrink-0 snap-start items-center justify-center">
            {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
            <img src={sl.src} alt={sl.title} onError={retryOnce} className="max-h-full max-w-full object-contain" />
          </li>
        ))}
      </ul>
      <p className="px-4 pb-6 pt-3 text-center text-sm font-bold text-paper">{s?.title}</p>
    </div>
  );
}

/** Галерея образов: лента со свайпом, превью снизу, по тапу во весь экран. */
export function Gallery({ slides, extra }: { slides: Slide[]; extra?: Slide }) {
  const track = useRef<HTMLUListElement>(null);
  const [i, setI] = useState(0);
  const [open, setOpen] = useState<{ list: Slide[]; start: number } | null>(null);
  if (slides.length === 0) return null;
  const s = slides[Math.min(i, slides.length - 1)];
  return (
    <section className="mt-5 print:hidden" aria-label="Галерея образов">
      <ul
        ref={track}
        onScroll={(e) => setI(activeIndex(e.currentTarget))}
        className="relative -mx-page-gutter flex snap-x snap-mandatory scroll-px-page-gutter gap-3 overflow-x-auto px-page-gutter pb-3"
      >
        {slides.map((sl, k) => (
          <li key={sl.key} className="w-4/5 shrink-0 snap-start">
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
                className={`aspect-portrait w-full rounded-media border-heavy border-ink bg-media object-cover shadow-pop ${sl.busy ? "opacity-40" : ""}`}
              />
              <span className="absolute left-3 top-3 rounded-pill border-2 border-ink bg-pop px-2.5 text-sm font-bold">
                {k + 1}
              </span>
              {sl.badge && (
                <span className="absolute bottom-3 left-3 rounded-pill border-2 border-ink bg-card px-2.5 text-sm font-bold">
                  {sl.badge}
                </span>
              )}
              {sl.busy && (
                <span className="absolute inset-0 grid place-items-center">
                  <span className="size-10 animate-spin rounded-pill border-4 border-ink border-t-transparent" />
                </span>
              )}
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-2 text-center">
        <p className="font-display text-lg leading-heading">{s?.title}</p>
        {s?.note && <p className="mt-1 text-sm text-muted">{s.note}</p>}
        <p className="mt-1 text-xs text-muted">Листай вбок, тапни, чтобы открыть во весь экран</p>
      </div>
      <ul className="mt-4 flex gap-2 overflow-x-auto pb-1" aria-label="Все образы">
        {extra && (
          <li className="w-14 shrink-0">
            <button type="button" onClick={() => setOpen({ list: [extra], start: 0 })} className="relative block w-full">
              {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
              <img src={extra.src} alt={extra.title} onError={retryOnce} className="aspect-portrait w-full rounded-thumb border-2 border-ink bg-media object-cover" />
              <span aria-hidden className="absolute inset-x-0 bottom-0.5 text-center text-xs font-bold text-paper text-shadow-cover">сейчас</span>
            </button>
          </li>
        )}
        {slides.map((sl, k) => (
          <li key={sl.key} className="w-14 shrink-0">
            <button
              type="button"
              onClick={() => scrollToSlide(track.current, k)}
              aria-label={`Образ ${k + 1}`}
              aria-current={k === i}
              className={`block w-full rounded-thumb border-2 ${k === i ? "border-ink ring-2 ring-accent" : "border-transparent opacity-70"}`}
            >
              {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
              <img src={sl.src} alt="" onError={retryOnce} className="aspect-portrait w-full rounded-thumb bg-media object-cover" />
            </button>
          </li>
        ))}
      </ul>
      {open && <Fullscreen slides={open.list} start={open.start} onClose={() => setOpen(null)} />}
    </section>
  );
}
