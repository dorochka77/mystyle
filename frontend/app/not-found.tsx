import type { Metadata } from "next";
import { SiteFooter, SiteHeader } from "@/features/site/SiteMenu";
import { cx, primaryButton } from "@/shared/ui/styles";

export const metadata: Metadata = { title: "Страница не найдена — MyFace Style" };

/** Своя 404 вместо стандартной английской: по-русски и с дорогой назад. */
export default function NotFound() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-site flex-col px-5 md:px-8">
      <SiteHeader logoClass="text-title" className="py-4" />
      <main className="flex flex-1 flex-col items-center justify-center py-16 text-center">
        <p className="font-display text-display leading-display tracking-display">404</p>
        <h1 className="mt-3 font-display text-title leading-heading">Такой страницы нет</h1>
        <p className="mt-3 max-w-intro text-body text-muted">
          Возможно, ссылка устарела или в ней опечатка. Начните с главной: там пример разбора и кнопка заказа.
        </p>
        <a href="/" className={cx("mt-8", primaryButton)}>На главную</a>
      </main>
      <SiteFooter />
    </div>
  );
}
