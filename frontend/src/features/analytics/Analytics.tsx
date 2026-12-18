"use client";
import { smallButton, smallOutlineButton, strongLink } from "@/shared/ui/styles";

import { useEffect, useRef, useState } from "react";
import {
  YM_ID,
  loadMetrika,
  readConsent,
  saveConsent,
  type Consent,
} from "@/features/analytics/metrika";

/**
 * Компактная плашка cookie у нижнего края экрана. Пока плашка открыта, добавляет
 * нижний отступ к body, чтобы никогда не перекрывать кнопки, загрузку фото и галерею.
 */
export function Analytics({ id = YM_ID }: { id?: string }) {
  const [consent, setConsent] = useState<Consent | "loading">("loading");
  const barRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const c = readConsent();
    setConsent(c);
    if (c === "yes" && id) loadMetrika(id);
  }, [id]);

  useEffect(() => {
    if (consent !== null) {
      document.body.style.paddingBottom = "";
      return;
    }
    const updatePad = () => {
      const h = barRef.current?.offsetHeight ?? 0;
      document.body.style.paddingBottom = h > 0 ? `${h + 12}px` : "80px";
    };
    updatePad();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(updatePad) : null;
    if (barRef.current && ro) ro.observe(barRef.current);
    return () => {
      ro?.disconnect();
      document.body.style.paddingBottom = "";
    };
  }, [consent]);

  if (consent !== null) return null;

  function answer(v: "yes" | "no") {
    saveConsent(v);
    setConsent(v);
    if (v === "yes" && id) loadMetrika(id);
  }

  return (
    <div
      ref={barRef}
      role="dialog"
      aria-label="Cookie"
      className="fixed inset-x-0 bottom-0 z-50 border-t border-line bg-card/95 px-3 py-2.5 text-xs shadow-lg backdrop-blur-sm sm:px-4 sm:text-sm print:hidden"
    >
      <div className="mx-auto flex max-w-purchase flex-col gap-2 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
        <p className="leading-snug">
          {id
            ? "Используем технические cookie и Яндекс Метрику для подсчёта посещений."
            : "Используем только технические cookie для входа и загрузки фото."}{" "}
          <a href="/cookies" className={strongLink}>
            Политика cookie
          </a>
        </p>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => answer("yes")}
            className={smallButton}
          >
            {id ? "Согласен" : "Принять"}
          </button>
          {id && (
            <button
              type="button"
              onClick={() => answer("no")}
              className={smallOutlineButton}
            >
              Только необходимые
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
