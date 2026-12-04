"use client";

import { useEffect, useState } from "react";
import { getMe } from "@/features/auth/auth";

export const DOCS = [
  ["/offer", "Оферта"],
  ["/privacy", "Конфиденциальность"],
  ["/cookies", "Cookie"],
  ["/consent", "Согласие на обработку данных"],
  ["/requisites", "Реквизиты"],
] as const;

/** Иконка бургера / крестика. */
export function BurgerIcon({ open }: { open: boolean }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className="size-6 fill-none stroke-current" strokeWidth="2" strokeLinecap="round">
      {open ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
    </svg>
  );
}

/** Шапка сайта: одна ссылка — «Войти» или «Мои разборы». Документы — в подвале. */
export function SiteMenu() {
  const [inside, setInside] = useState(false);
  useEffect(() => {
    void getMe().then((r) => setInside(r.ok));
  }, []);
  const [href, label] = inside ? ["/account", "Мои разборы"] : ["/login", "Войти"];
  return (
    <nav aria-label="Разделы" className="text-sm font-semibold">
      <a href={href} className="inline-flex rounded-pill border-control border-ink bg-card px-4 py-1.5 font-extrabold shadow-pop-sm hover:bg-highlight">{label}</a>
    </nav>
  );
}

/** Подвал сайта со всеми документами. */
export function SiteFooter() {
  return (
    <footer className="flex flex-col gap-1.5 border-t border-line pt-5 pb-8 text-caption text-muted md:flex-row md:justify-between">
      <span>© 2026 MyFace Style</span>
      <span className="flex flex-wrap gap-x-3 gap-y-1">
        {DOCS.map(([href, label]) => (
          <a key={href} href={href} className="underline underline-offset-2">{label}</a>
        ))}
      </span>
    </footer>
  );
}
