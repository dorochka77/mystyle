import type { ReactNode } from "react";
import { LEGAL_DATE, OPERATOR, isPlaceholder } from "@/features/legal/legal";
import { Logo } from "@/shared/ui/Logo";
import { SiteMenu } from "@/features/site/SiteMenu";

/** Значение реквизита: заглушка подсвечивается, чтобы её нельзя было не заметить. */
export function Req({ v }: { v: string }) {
  return isPlaceholder(v) ? (
    <mark className="rounded-thumb bg-highlight px-1 text-ink">{v}</mark>
  ) : (
    <>{v}</>
  );
}

export function OperatorLine() {
  return (
    <>
      индивидуальный предприниматель <Req v={OPERATOR.name} />, ИНН{" "}
      <Req v={OPERATOR.inn} />, ОГРНИП <Req v={OPERATOR.ogrnip} />
    </>
  );
}

export function LegalPage({
  title,
  date = LEGAL_DATE,
  children,
}: {
  title: string;
  /** Редакция страницы, если она новее общей LEGAL_DATE. */
  date?: string;
  children: ReactNode;
}) {
  const draft = Object.values(OPERATOR).some(isPlaceholder);
  return (
    <div className="mx-auto max-w-legal px-page-gutter pt-page-gutter pb-16">
      <header className="flex items-center justify-between">
        <a href="/" className="text-control"><Logo /></a>
        <SiteMenu />
      </header>
      <h1 className="mt-8 font-display text-legal-title leading-display break-words">
        {title}
      </h1>
      <p className="mt-3 text-sm text-muted">Редакция от {date}</p>
      {draft && (
        <p className="mt-4 rounded-card bg-highlight p-4 text-sm font-semibold">
          Реквизиты оператора скоро будут добавлены. Выделенные места —
          временные.
        </p>
      )}
      <div className="legal mt-6 space-y-4 text-body leading-relaxed [&_h2]:mt-8 [&_h2]:font-display [&_h2]:text-xl [&_li]:ml-5 [&_li]:list-disc [&_ul]:space-y-1.5">
        {children}
      </div>
    </div>
  );
}
