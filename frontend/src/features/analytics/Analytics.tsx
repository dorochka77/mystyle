"use client";
import { smallButton, smallOutlineButton, strongLink } from "@/shared/ui/styles";

import { useEffect, useState } from "react";
import {
  YM_ID,
  loadMetrika,
  readConsent,
  saveConsent,
  type Consent,
} from "@/features/analytics/metrika";

/**
 * Плашка cookie снизу экрана. Без счётчика Метрики на сайте только технические cookie —
 * показываем уведомление с одной кнопкой «Принять». Со счётчиком Метрика грузится только после «Согласен».
 */
export function Analytics({ id = YM_ID }: { id?: string }) {
  const [consent, setConsent] = useState<Consent | "loading">("loading");

  useEffect(() => {
    const c = readConsent();
    setConsent(c);
    if (c === "yes" && id) loadMetrika(id);
  }, [id]);

  if (consent !== null) return null;

  function answer(v: "yes" | "no") {
    saveConsent(v);
    setConsent(v);
    if (v === "yes" && id) loadMetrika(id);
  }

  return (
    <div
      role="dialog"
      aria-label="Cookie"
      className="fixed inset-x-3 bottom-3 z-50 mx-auto max-w-purchase rounded-card border border-line bg-card p-4 text-sm shadow-lg"
    >
      <p>
        {id
          ? "Мы используем технические cookie, без которых сайт не работает, и хотим считать посещения через Яндекс Метрику."
          : "Мы используем только технические cookie: без них не работают вход и загрузка фото."}{" "}
        Подробнее — в{" "}
        <a href="/cookies" className={strongLink}>
          политике cookie
        </a>
        .
      </p>
      <div className="mt-3 flex gap-2">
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
  );
}
