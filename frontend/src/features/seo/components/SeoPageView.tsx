import { RAZBOR_PATH } from "@/features/mystyle/Landing";
import { SiteFooter, SiteHeader } from "@/features/site/SiteMenu";
import {
  JsonLd,
  buildArticleSchema,
  buildBreadcrumbSchema,
  buildFaqSchema,
  buildServiceSchema,
} from "@/shared/seo/JsonLd";
import { cx, primaryButton } from "@/shared/ui/styles";
import type { SeoPageData } from "../types";

const FACT_BG = ["bg-yellow", "bg-pink-soft", "bg-raised", "bg-peach"] as const;
const CARD = "rounded-card border-heavy border-ink bg-card p-5 shadow-pop";

const CATEGORY_CRUMB: Record<SeoPageData["category"], { name: string; path: string } | null> = {
  strizhki: { name: "Каталог стрижек", path: "/strizhki" },
  okrashivanie: { name: "Окрашивание", path: "/okrashivanie" },
  blog: { name: "Блог и гиды", path: "/blog" },
  service: null,
};

function CtaCard({ heading, text, tone = "bg-yellow" }: { heading: string; text: string; tone?: string }) {
  return (
    <aside className={cx("rounded-card border-heavy border-ink p-6 shadow-pop md:p-8", tone)}>
      <h2 className="font-display text-heading leading-heading uppercase">{heading}</h2>
      <p className="mt-3 max-w-2xl text-body font-medium">{text}</p>
      <div className="mt-5 flex flex-wrap items-center gap-4">
        <a
          href={RAZBOR_PATH}
          className={cx("inline-flex items-center justify-center text-center", primaryButton)}
        >
          Примерить на своём фото бесплатно
        </a>
        <span className="inline-flex items-center rounded-media border-control border-ink bg-card px-3.5 py-2 text-caption font-extrabold shadow-pop-sm">
          Бесплатный мини-разбор, полный — 200 ₽
        </span>
      </div>
      <p className="mt-3 text-caption font-semibold text-muted">
        Работает прямо в браузере — ничего скачивать не нужно.
      </p>
    </aside>
  );
}

export function SeoPageView({
  page,
  relatedPages,
}: {
  page: SeoPageData;
  relatedPages: SeoPageData[];
}) {
  const parentCrumb = CATEGORY_CRUMB[page.category];
  const crumbs = [
    { name: "Главная", path: "/" },
    ...(parentCrumb ? [parentCrumb] : []),
    { name: page.shortTitle, path: page.path },
  ];

  const tocItems = [
    ...page.sections.map((s) => ({ id: s.id, label: s.heading })),
    { id: "fit-table", label: page.fitTableTitle },
    { id: "master-phrases", label: page.masterTitle },
    { id: "faq", label: "Частые вопросы" },
  ];

  const structuredData = [
    buildBreadcrumbSchema(crumbs),
    page.schemaType === "Service"
      ? buildServiceSchema({ name: page.h1, description: page.description, path: page.path })
      : buildArticleSchema({
          title: page.h1,
          description: page.description,
          path: page.path,
          datePublished: page.updatedAt,
          dateModified: page.updatedAt,
        }),
    buildFaqSchema(page.faq),
  ];

  return (
    <div className="mx-auto flex min-h-dvh max-w-site flex-col px-5 md:px-8">
      <SiteHeader logoClass="text-2xl sm:text-title" className="py-4" />

      <main className="flex-1 pb-14">
        <nav aria-label="Хлебные крошки" className="pt-2 pb-4 text-caption font-semibold text-muted">
          <ol className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {crumbs.map((crumb, index) => (
              <li key={crumb.path} className="inline-flex items-center gap-2">
                {index > 0 && <span aria-hidden="true">/</span>}
                {index < crumbs.length - 1 ? (
                  <a href={crumb.path} className="underline underline-offset-2 hover:text-ink">
                    {crumb.name}
                  </a>
                ) : (
                  <span className="text-ink">{crumb.name}</span>
                )}
              </li>
            ))}
          </ol>
        </nav>

        <article className="mx-auto max-w-report">
          <header className="pb-8">
            <span className="inline-flex items-center rounded-pill border-control border-ink bg-yellow px-3.5 py-1 text-caption font-extrabold uppercase shadow-pop-sm">
              {page.badge}
            </span>
            <h1 className="mt-4 font-display text-title leading-heading uppercase md:text-display">
              {page.h1}
            </h1>
            <p className="mt-4 text-lead leading-relaxed font-medium text-ink">{page.lead}</p>

            <div className="mt-6 flex flex-wrap items-center gap-4">
              <a
                href={RAZBOR_PATH}
                className={cx("inline-flex items-center justify-center text-center", primaryButton)}
              >
                Примерить на своём фото бесплатно
              </a>
              <p className="text-caption font-semibold text-muted">
                Работает прямо в браузере — ничего скачивать не нужно
              </p>
            </div>
          </header>

          {page.quickFacts.length > 0 && (
            <section aria-label="Коротко о главном" className="pb-8">
              <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {page.quickFacts.map((fact, idx) => (
                  <li
                    key={fact.label}
                    className={cx(
                      "rounded-card border-heavy border-ink p-4 shadow-pop-sm",
                      FACT_BG[idx % FACT_BG.length],
                    )}
                  >
                    <p className="text-caption font-extrabold uppercase text-muted">{fact.label}</p>
                    <p className="mt-1 text-body font-bold text-ink">{fact.value}</p>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <nav aria-label="Содержание" className={cx(CARD, "mb-10 bg-raised")}>
            <p className="font-display text-control uppercase">Содержание</p>
            <ol className="mt-3 grid gap-2 text-body font-semibold sm:grid-cols-2">
              {tocItems.map((item, idx) => (
                <li key={item.id}>
                  <a href={`#${item.id}`} className="underline underline-offset-2 hover:text-accent">
                    {idx + 1}. {item.label}
                  </a>
                </li>
              ))}
            </ol>
          </nav>

          <div className="space-y-10">
            {page.sections.map((section, sectionIdx) => (
              <div key={section.id} className="space-y-8">
                <section id={section.id} aria-labelledby={`h-${section.id}`} className="space-y-4">
                  <h2 id={`h-${section.id}`} className="font-display text-section leading-heading uppercase">
                    {section.heading}
                  </h2>
                  {section.paragraphs.map((p, i) => (
                    <p key={i} className="text-body leading-relaxed font-medium text-ink">
                      {p}
                    </p>
                  ))}
                  {section.bullets && section.bullets.length > 0 && (
                    <ul className="list-disc space-y-2 pl-6 text-body leading-relaxed font-medium text-ink">
                      {section.bullets.map((b, i) => (
                        <li key={i}>{b}</li>
                      ))}
                    </ul>
                  )}
                  {section.subsections && section.subsections.length > 0 && (
                    <div className="space-y-5 pt-2">
                      {section.subsections.map((sub) => (
                        <div key={sub.heading} className="rounded-card border-control border-ink bg-card p-5 shadow-pop-sm">
                          <h3 className="font-display text-control leading-heading uppercase">{sub.heading}</h3>
                          <div className="mt-3 space-y-3">
                            {sub.paragraphs.map((p, i) => (
                              <p key={i} className="text-body leading-relaxed font-medium text-ink">
                                {p}
                              </p>
                            ))}
                            {sub.bullets && sub.bullets.length > 0 && (
                              <ul className="list-disc space-y-1.5 pl-5 text-body leading-relaxed font-medium text-ink">
                                {sub.bullets.map((b, i) => (
                                  <li key={i}>{b}</li>
                                ))}
                              </ul>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </section>

                {sectionIdx === 1 && (
                  <CtaCard heading={page.ctaHeading} text={page.ctaText} tone="bg-pink-soft" />
                )}
              </div>
            ))}

            <section id="fit-table" aria-labelledby="h-fit-table" className="space-y-4">
              <h2 id="h-fit-table" className="font-display text-section leading-heading uppercase">
                {page.fitTableTitle}
              </h2>
              <div className="table-scroll overflow-x-auto rounded-card border-heavy border-ink bg-card shadow-pop" tabIndex={0}>
                <table className="w-full border-collapse text-left text-body">
                  <thead>
                    <tr className="border-b-2 border-ink bg-yellow font-display text-caption uppercase">
                      <th className="p-4">Параметр</th>
                      <th className="p-4">Кому идёт</th>
                      <th className="p-4">Кому лучше другой вариант</th>
                    </tr>
                  </thead>
                  <tbody>
                    {page.fitTable.map((row) => (
                      <tr key={row.criteria} className="border-b border-line last:border-b-0 align-top">
                        <th scope="row" className="p-4 font-extrabold text-ink">
                          {row.criteria}
                        </th>
                        <td className="p-4 font-medium text-ink">{row.fits}</td>
                        <td className="p-4 font-medium text-muted">{row.alternative}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section id="master-phrases" aria-labelledby="h-master-phrases" className="space-y-4">
              <h2 id="h-master-phrases" className="font-display text-section leading-heading uppercase">
                {page.masterTitle}
              </h2>
              <p className="text-body leading-relaxed font-medium text-ink">{page.masterIntro}</p>
              <div className="grid gap-4 md:grid-cols-2">
                {page.masterPhrases.map((item) => (
                  <div key={item.label} className={cx(CARD, "bg-raised")}>
                    <p className="text-caption font-extrabold uppercase text-muted">{item.label}</p>
                    <p className="mt-2 text-body leading-relaxed font-bold text-ink">«{item.phrase}»</p>
                  </div>
                ))}
              </div>
            </section>

            <section id="faq" aria-labelledby="h-faq" className="space-y-5">
              <h2 id="h-faq" className="font-display text-section leading-heading uppercase">
                Частые вопросы
              </h2>
              <div className="grid gap-5 md:grid-cols-2">
                {page.faq.map((item) => (
                  <details key={item.q} className={CARD}>
                    <summary className="flex min-h-11 cursor-pointer items-center py-1 font-extrabold">
                      {item.q}
                    </summary>
                    <p className="mt-2 text-body leading-relaxed font-medium text-ink">{item.a}</p>
                  </details>
                ))}
              </div>
            </section>

            <CtaCard heading={page.ctaHeading} text={page.ctaText} tone="bg-yellow" />

            {relatedPages.length > 0 && (
              <section aria-labelledby="h-related" className="space-y-5 pt-2">
                <h2 id="h-related" className="font-display text-section leading-heading uppercase">
                  Смотрите также
                </h2>
                <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
                  {relatedPages.map((rel) => (
                    <li key={rel.path} className={cx(CARD, "flex flex-col justify-between")}>
                      <div>
                        <span className="inline-flex rounded-pill border-control border-ink bg-raised px-2.5 py-0.5 text-caption font-extrabold uppercase">
                          {rel.badge}
                        </span>
                        <h3 className="mt-3 font-display text-control leading-heading uppercase">
                          <a href={rel.path} className="hover:underline underline-offset-2">
                            {rel.shortTitle}
                          </a>
                        </h3>
                        <p className="mt-2 text-caption leading-relaxed font-medium text-muted">
                          {rel.cardSummary}
                        </p>
                      </div>
                      <a
                        href={rel.path}
                        className="mt-4 inline-flex min-h-11 items-center text-caption font-extrabold underline underline-offset-2"
                      >
                        Читать подробнее →
                      </a>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        </article>
      </main>

      <SiteFooter />
      <JsonLd data={structuredData} />
    </div>
  );
}
