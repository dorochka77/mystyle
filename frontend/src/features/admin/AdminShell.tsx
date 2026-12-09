"use client";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { BurgerIcon } from "@/features/site/SiteMenu";
import { ErrorText } from "@/shared/ui/ErrorText";
import { Logo } from "@/shared/ui/Logo";
import { cx } from "@/shared/ui/styles";
import { btnGhost } from "@/features/admin/styles";

export const NAV_GROUPS = [
  [
    { key: "funnel", title: "Посещения" },
    { key: "summary", title: "Сводка" },
    { key: "users", title: "Пользователи" },
    { key: "generations", title: "Генерации" },
    { key: "payments", title: "Платежи" },
  ],
  [
    { key: "products", title: "Видео" },
    { key: "studio", title: "Шаблоны" },
  ],
] as const;
export const SECTIONS = NAV_GROUPS.flat();
export type Section = (typeof SECTIONS)[number]["key"];

/**
 * Навбар раздела: «Назад» (на открытой записи), заголовок, счётчики (meta)
 * и справа — фильтры и кнопки одной строкой (toolbar). На странице — только контент.
 */
export type LayoutOptions = { toolbar?: ReactNode; meta?: ReactNode; back?: () => void; title?: string };
export type Layout = (content: ReactNode, options?: LayoutOptions) => ReactNode;

/** Кнопка «Назад» в навбаре: такая же кнопка, как остальные. */
export function BackButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className={cx(btnGhost, "flex flex-none items-center gap-1.5")}>
      <span aria-hidden>←</span> Назад
    </button>
  );
}

function SideNav({ section, onSelect, onLogout, exiting }: {
  section: Section; onSelect: (s: Section) => void; onLogout: () => void; exiting: boolean;
}) {
  return (
    <div className="flex h-full flex-col">
      <a href="/" className="px-3 text-control"><Logo /></a>
      <nav aria-label="Разделы админки" className="mt-8 grid gap-0.5">
        {NAV_GROUPS.map((group, index) => (
          <div
            key={group[0].key}
            className={index > 0 ? "mt-3 grid gap-0.5 border-t border-line pt-3" : "grid gap-0.5"}
          >
            {group.map((s) => (
              <button
                key={s.key}
                type="button"
                aria-current={section === s.key ? "page" : undefined}
                onClick={() => onSelect(s.key)}
                className={cx(
                  "rounded-action px-3 py-2.5 text-left text-sm font-semibold",
                  section === s.key ? "bg-raised text-ink" : "text-muted hover:bg-card hover:text-ink",
                )}
              >
                {s.title}
              </button>
            ))}
          </div>
        ))}
      </nav>
      <div className="mt-auto grid gap-0.5 border-t border-line pt-3">
        <button
          type="button"
          disabled={exiting}
          onClick={onLogout}
          className="rounded-action px-3 py-2.5 text-left text-sm font-semibold text-muted hover:bg-card hover:text-ink disabled:opacity-50"
        >
          {exiting ? "Выходим…" : "Выйти"}
        </button>
      </div>
    </div>
  );
}

/**
 * Каркас админки: сайдбар слева (20%), сверху навбар с действиями раздела.
 * На телефоне сайдбар прячется в бургер.
 */
export function AdminShell({ section, onSelect, onLogout, exiting, error, options = {}, focusHeading = false, children }: {
  section: Section; focusHeading?: boolean; onSelect: (s: Section) => void; onLogout: () => void; exiting: boolean;
  error?: string | null; options?: LayoutOptions; children: ReactNode;
}) {
  const { toolbar, meta, back } = options;
  const [menu, setMenu] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  // Смена раздела переводит фокус на его заголовок: экранный диктор объявит, куда попали.
  useEffect(() => {
    if (focusHeading) heading.current?.focus();
  }, [section, focusHeading]);
  const sectionTitle = SECTIONS.find((s) => s.key === section)?.title ?? "";
  const title = options.title ?? sectionTitle;
  useEffect(() => {
    if (!menu) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false);
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [menu]);
  const select = (s: Section) => {
    setMenu(false);
    onSelect(s);
  };
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-admin">
      <a href="#admin-content" className="sr-only focus:not-sr-only">К содержимому</a>
      <aside className="sticky top-0 hidden h-dvh border-r border-line px-3 py-5 lg:block">
        <SideNav section={section} onSelect={select} onLogout={onLogout} exiting={exiting} />
      </aside>
      {menu && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button type="button" aria-label="Закрыть меню" className="absolute inset-0 size-full bg-media/70" onClick={() => setMenu(false)} />
          <aside id="admin-menu" className="relative flex h-dvh w-4/5 max-w-settings flex-col border-r border-line bg-paper px-3 py-5 pb-safe-action">
            <SideNav section={section} onSelect={select} onLogout={onLogout} exiting={exiting} />
          </aside>
        </div>
      )}
      <div className="min-w-0">
        <header aria-label="Панель действий" className="sticky top-0 z-30 border-b border-line bg-paper px-page-gutter py-3 lg:px-8">
          <div className="flex flex-col gap-3 lg:flex-row lg:flex-wrap lg:items-center lg:gap-x-3 lg:gap-y-2">
            <div className="flex min-h-10 min-w-0 items-center gap-3 lg:mr-auto">
              <button
                type="button"
                className="-ml-2 grid size-10 flex-none place-items-center lg:hidden"
                aria-label="Открыть меню"
                aria-expanded={menu}
                aria-controls="admin-menu"
                onClick={() => setMenu(true)}
              >
                <BurgerIcon open={false} />
              </button>
              {back && <BackButton onClick={back} />}
              <div className="flex min-w-0 items-baseline gap-2">
                <h1 ref={heading} tabIndex={-1} className="admin-heading truncate text-base font-semibold">{title}</h1>
                {meta && <span className="flex-none text-sm text-muted">{meta}</span>}
              </div>
            </div>
            {toolbar && (
              <div className="flex flex-wrap items-center gap-2">{toolbar}</div>
            )}
          </div>
        </header>
        <main id="admin-content" tabIndex={-1} className="min-w-0">
          {error && <ErrorText className="px-page-gutter pt-4 lg:px-8">{error}</ErrorText>}
          {children}
        </main>
      </div>
    </div>
  );
}
