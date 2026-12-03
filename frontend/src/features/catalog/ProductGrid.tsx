"use client";
/* eslint-disable @next/next/no-img-element -- кадр и превью витрины из нашего API */
import { useEffect, useRef, useState, type RefObject } from "react";
import type { Product } from "@/features/catalog/api";
import { KindPill } from "@/shared/ui/KindPill";

/** Сетка сюжетов в ленте категории. Сразу виден кадр; у видео при появлении
 * на экране запускается короткое тихое превью самого примера. Цена — только на шаге оплаты. */
export function ProductGrid({ products, showKind = true }: { products: Product[]; showKind?: boolean }) {
  return (
    <ul className="grid grid-cols-2 gap-3 md:grid-cols-4">
      {products.map((s) => (
        <li key={s.slug}>
          <a href={`/s/${s.slug}`} className="group block">
            <Card product={s} />
            <span className="mt-2 flex items-baseline gap-2">
              <span className="text-body font-semibold">{s.title}</span>
              {showKind ? <KindPill kind={s.kind} /> : null}
            </span>
          </a>
        </li>
      ))}
    </ul>
  );
}

function Card({ product }: { product: Product }) {
  const frame = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const visible = useVisible(frame);
  const reduceMotion = usePrefersReducedMotion();
  const [load, setLoad] = useState(false);
  const isVideo = product.kind !== "photo";

  useEffect(() => {
    if (visible && isVideo && !reduceMotion) setLoad(true);
  }, [visible, isVideo, reduceMotion]);

  useEffect(() => {
    const node = video.current;
    if (!node) return;
    if (visible && !reduceMotion) void node.play();
    else node.pause();
  }, [visible, load, reduceMotion]);

  return (
    <div
      ref={frame}
      className="relative aspect-story overflow-hidden rounded-media bg-media transition-transform duration-300 group-hover:-translate-y-1"
    >
      <img
        src={product.poster_url}
        alt=""
        loading="lazy"
        className="size-full object-cover object-story"
      />
      {isVideo && load && (
        <video
          ref={video}
          src={product.preview_url}
          muted
          loop
          playsInline
          preload="auto"
          aria-hidden
          className="absolute inset-0 size-full object-cover object-story"
        />
      )}
    </div>
  );
}

function useVisible(ref: RefObject<Element | null>) {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver((entries) => {
      const entry = entries[0];
      if (entry) setVisible(entry.isIntersecting);
    }, { rootMargin: "200px" });
    io.observe(el);
    return () => io.disconnect();
  }, [ref]);
  return visible;
}

function usePrefersReducedMotion() {
  const [reduce, setReduce] = useState(false);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setReduce(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);
  return reduce;
}
