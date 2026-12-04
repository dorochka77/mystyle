import type { ReactNode } from "react";
import { Logo } from "@/shared/ui/Logo";

/** Окно входа: логотип сверху, карточка по центру экрана, подсказка под карточкой. */
export function AuthCard({ title, children, footer }: { title: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center px-page-gutter py-10">
      <a href="/" className="inline-flex min-h-11 items-center text-lead"><Logo /></a>
      <section className="mt-8 w-full max-w-purchase-inner rounded-card border-heavy border-ink bg-card p-6 shadow-pop md:p-10">
        <h1 className="font-display text-heading uppercase leading-heading">{title}</h1>
        {children}
      </section>
      {footer && <p className="mt-6 max-w-purchase-inner text-center text-sm text-muted">{footer}</p>}
    </main>
  );
}
