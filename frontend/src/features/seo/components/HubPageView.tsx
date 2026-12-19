import { RAZBOR_PATH } from "@/features/mystyle/Landing";
import { SiteFooter, SiteHeader } from "@/features/site/SiteMenu";
import { SITE_URL } from "@/shared/seo";
import { JsonLd, buildBreadcrumbSchema, buildFaqSchema } from "@/shared/seo/JsonLd";
import { cx, primaryButton } from "@/shared/ui/styles";
import type { HubPageData, SeoPageData } from "../types";

const CARD = "rounded-card border-heavy border-ink bg-card p-5 shadow-pop";
const ACCENT_BG = ["bg-yellow", "bg-pink-soft", "bg-raised", "bg-peach", "bg-sky", "bg-lilac"] as const;

export function HubPageView({
  hub,
  pages,
  commercialPages,
}: {
  hub: HubPageData;
  pages: SeoPageData[];
  commercialPages: SeoPageData[];
}) {
  const crumbs = [
    { name: "Главная", path: "/" },
    { name: hub.h1, path: hub.path },
  ];

  const collectionSchema = {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name: hub.h1,
    description: hub.description,
    url: `${SITE_URL}${hub.path}`,
    inLanguage: "ru",
    mainEntity: {
      "@type": "ItemList",
      itemListElement: pages.map((p, index) => ({
        "@type": "ListItem",
        position: index + 1,
        name: p.shortTitle,
        url: `${SITE_URL}${p.path}`,
      })),
    },
  };

  const structuredData = [
    buildBreadcrumbSchema(crumbs),
    collectionSchema,
    buildFaqSchema(hub.faq),
  ];

  return (
    <div className="mx-auto flex min-h-dvh max-w-site flex-col px-5 md:px-8">
      <SiteHeader logoClass="text-2xl sm:text-title" className="py-4" />

      <main className="flex-1 pb-14">
        <nav aria-label="Хлебные крошки" className="pt-2 pb-4 text-caption font-semibold text-muted">
          <ol className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <li>
              <a href="/" className="underline underline-offset-2 hover:text-ink">
                Главная
              </a>
            </li>
            <li aria-hidden="true">/</li>
            <li className="text-ink">{hub.h1}</li>
          </ol>
        </nav>

        <header className="max-w-report pb-8">
          <span className="inline-flex items-center rounded-pill border-control border-ink bg-yellow px-3.5 py-1 text-caption font-extrabold uppercase shadow-pop-sm">
            {hub.badge}
          </span>
          <h1 className="mt-4 font-display text-title leading-heading uppercase md:text-display">
            {hub.h1}
          </h1>
          <p className="mt-4 text-lead leading-relaxed font-medium text-ink">{hub.lead}</p>
          <div className="mt-4 space-y-3">
            {hub.introParagraphs.map((p, idx) => (
              <p key={idx} className="text-body leading-relaxed font-medium text-muted">
                {p}
              </p>
            ))}
          </div>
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

        <section aria-labelledby="h-hub-list" className="pb-12">
          <h2 id="h-hub-list" className="pb-5 font-display text-section uppercase">
            Подробные разборы
          </h2>
          <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {pages.map((page, idx) => (
              <li key={page.path} className={cx(CARD, "flex flex-col justify-between")}>
                <div>
                  <span
                    className={cx(
                      "inline-flex rounded-pill border-control border-ink px-3 py-0.5 text-caption font-extrabold uppercase",
                      ACCENT_BG[idx % ACCENT_BG.length],
                    )}
                  >
                    {page.badge}
                  </span>
                  <h3 className="mt-3 font-display text-control leading-heading uppercase">
                    <a href={page.path} className="hover:underline underline-offset-2">
                      {page.shortTitle}
                    </a>
                  </h3>
                  <p className="mt-2 text-body leading-relaxed font-medium text-muted">
                    {page.cardSummary}
                  </p>
                  {page.quickFacts.length > 0 && (
                    <dl className="mt-4 space-y-1 border-t border-line pt-3 text-caption">
                      {page.quickFacts.slice(0, 2).map((f) => (
                        <div key={f.label} className="flex justify-between gap-2">
                          <dt className="font-bold text-muted">{f.label}:</dt>
                          <dd className="text-right font-semibold text-ink">{f.value}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                </div>
                <a
                  href={page.path}
                  className="mt-4 inline-flex min-h-11 items-center text-caption font-extrabold underline underline-offset-2"
                >
                  Открыть разбор →
                </a>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="h-services" className="pb-12">
          <h2 id="h-services" className="pb-5 font-display text-section uppercase">
            Онлайн-подбор по вашему фото
          </h2>
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {commercialPages.map((service) => (
              <li key={service.path} className={cx(CARD, "bg-raised")}>
                <h3 className="font-display text-control leading-heading uppercase">
                  <a href={service.path} className="hover:underline underline-offset-2">
                    {service.shortTitle}
                  </a>
                </h3>
                <p className="mt-2 text-caption leading-relaxed font-medium text-muted">
                  {service.cardSummary}
                </p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="h-hub-faq" className="pb-12">
          <h2 id="h-hub-faq" className="pb-5 font-display text-section uppercase">
            Частые вопросы
          </h2>
          <div className="grid gap-5 md:grid-cols-2">
            {hub.faq.map((item) => (
              <details key={item.q} className={CARD}>
                <summary className="flex min-h-11 cursor-pointer items-center py-1 font-extrabold">
                  {item.q}
                </summary>
                <p className="mt-2 text-body leading-relaxed font-medium text-ink">{item.a}</p>
              </details>
            ))}
          </div>
        </section>

        <aside className="rounded-card border-heavy border-ink bg-yellow p-6 shadow-pop md:p-8">
          <h2 className="font-display text-heading leading-heading uppercase">{hub.ctaHeading}</h2>
          <p className="mt-3 max-w-2xl text-body font-medium">{hub.ctaText}</p>
          <div className="mt-5 flex flex-wrap items-center gap-4">
            <a
              href={RAZBOR_PATH}
              className={cx("inline-flex items-center justify-center text-center", primaryButton)}
            >
              Примерить на своём фото бесплатно
            </a>
            <span className="inline-flex items-center rounded-media border-control border-ink bg-card px-3.5 py-2 text-caption font-extrabold shadow-pop-sm">
              Полный разбор — 200 ₽
            </span>
            <a
              href="/kak-ustroen-razbor"
              className="inline-flex min-h-11 items-center text-body font-bold underline underline-offset-4"
            >
              Как устроен разбор →
            </a>
          </div>
          <p className="mt-3 text-caption font-semibold text-muted">
            Работает прямо в браузере — ничего скачивать не нужно.
          </p>
        </aside>
      </main>

      <SiteFooter />
      <JsonLd data={structuredData} />
    </div>
  );
}
