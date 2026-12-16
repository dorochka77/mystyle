"use client";

import { useEffect, useState } from "react";
import { getMe } from "@/features/auth/auth";
import type { ReactNode } from "react";
import { Logo } from "@/shared/ui/Logo";
import { cx } from "@/shared/ui/styles";

/** Ссылка-кнопка в шапке: «Войти» или «Мои разборы». Высота 44 px под палец. */
export const pillLink =
  "inline-flex min-h-11 shrink-0 items-center whitespace-nowrap rounded-pill border-control border-ink bg-card px-3 font-extrabold shadow-pop-sm transition-colors hover:bg-highlight sm:px-5";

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
export function SiteMenu({ account = false }: { account?: boolean }) {
  const [inside, setInside] = useState(account);
  useEffect(() => {
    // Внутри заказа ссылка всегда ведёт в кабинет: лишний запрос не нужен.
    if (!account) void getMe().then((r) => setInside(r.ok));
  }, [account]);
  const [href, label] = inside ? ["/account", "Мои разборы"] : ["/login", "Войти"];
  return (
    <nav aria-label="Разделы" className="text-sm font-semibold">
      <a href={href} className={pillLink}>{label}</a>
    </nav>
  );
}

/** Шапка всех страниц: логотип ведёт на главную, справа «Войти» или «Мои разборы». */
export function SiteHeader({ logoClass = "text-control", className, extra, account }: { logoClass?: string; className?: string; extra?: ReactNode; account?: boolean }) {
  return (
    <header className={cx("relative z-10 flex items-center justify-between gap-3 text-sm font-semibold", className)}>
      <a href="/" className={cx("inline-flex min-h-11 items-center", logoClass)}><Logo /></a>
      <span className="flex items-center gap-3">
        {extra}
        <SiteMenu account={account} />
      </span>
    </header>
  );
}

/** Подвал сайта со всеми документами. */
export function SiteFooter() {
  return (
    <footer className="flex flex-col gap-1.5 border-t border-line pt-5 pb-8 text-caption text-muted md:flex-row md:justify-between">
      <span>© 2026 MyFace Style</span>
      <span className="flex flex-wrap gap-x-4">
        {DOCS.map(([href, label]) => (
          <a key={href} href={href} className="inline-flex min-h-11 items-center underline underline-offset-2">{label}</a>
        ))}
      </span>
    </footer>
  );
}
