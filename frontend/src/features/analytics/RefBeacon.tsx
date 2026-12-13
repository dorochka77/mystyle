"use client";

import { useEffect } from "react";

/** Адрес ссылки блогера: латиница, цифры и дефис. Всё остальное не отправляем. */
const REF = /^[a-z0-9][a-z0-9-]{0,39}$/;

/** Ссылка блогера `/?ref=slug`: сервер запомнит партнёра в cookie на 30 дней. */
export function refFromSearch(search: string): string | null {
  const ref = new URLSearchParams(search).get("ref")?.trim().toLowerCase() ?? "";
  return REF.test(ref) ? ref : null;
}

export function RefBeacon() {
  useEffect(() => {
    const ref = refFromSearch(window.location.search);
    if (!ref || window.location.pathname.startsWith("/admin")) return;
    void fetch("/api/partners/click", {
      method: "POST",
      credentials: "same-origin",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ ref }),
      keepalive: true,
    }).catch(() => {
      // Переход по ссылке не должен мешать странице.
    });
  }, []);
  return null;
}
