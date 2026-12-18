import { SiteFooter, SiteHeader } from "@/features/site/SiteMenu";
import { Faq, StructuredData } from "@/features/mystyle/Faq";
import { HeroCollage, SampleReport } from "@/features/mystyle/Sample";
import { cx, primaryButton } from "@/shared/ui/styles";

export const RAZBOR_PATH = "/s/razbor";

const WHAT = [
  ["8 образов на вашем лице", "bg-yellow"],
  ["Фраза для мастера", "bg-pink-soft"],
  ["Цветотип и палитра", "bg-raised"],
  ["Форма лица", "bg-peach"],
  ["Гайд по макияжу", "bg-sky"],
  ["PDF на A4", "bg-lilac"],
] as const;

const STEPS = [
  "Загрузите одно фото",
  "Получите бесплатный мини-разбор",
  "Откройте полный разбор за 200 ₽",
] as const;

const card = "rounded-card border-heavy border-ink p-5 shadow-pop";

export function Landing() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-site flex-col px-5 md:px-8">
      <SiteHeader logoClass="text-2xl sm:text-title" className="py-4" />

      <main className="flex-1">
        <section className="grid items-center gap-10 pt-6 pb-12 lg:grid-cols-hero lg:pt-12 lg:pb-16">
          <div className="min-w-0">
            <h1 className="max-w-3xl font-display text-hero-mobile leading-hero uppercase lg:text-hero">
              Какие <span className="whitespace-nowrap rounded-media bg-pop px-2 py-0.5">стрижки</span> и <span className="whitespace-nowrap rounded-media bg-pop px-2 py-0.5">окрашивания</span>{" "}
              <span className="whitespace-nowrap">идут именно вам</span>
            </h1>

            <div className="mt-7 flex flex-wrap items-center justify-center gap-4 lg:justify-start">
              <a href={RAZBOR_PATH} className={cx("inline-flex items-center gap-3", primaryButton)}>
                Попробовать бесплатно
              </a>
              <div
                aria-label="Полный разбор 200 ₽"
                className="inline-flex shrink-0 -rotate-3 items-baseline gap-0.5 rounded-media border-heavy border-ink bg-yellow px-4 py-1.5 font-display shadow-pop-sm"
              >
                <span className="text-feature leading-none">200</span>
                <span className="text-section leading-none">₽</span>
              </div>
            </div>
          </div>
          <HeroCollage />
        </section>

        <SampleReport />

        <section aria-labelledby="what" className="pb-12">
          <h2 id="what" className="pb-5 font-display text-section uppercase">Что вы получите</h2>
          <ul className="grid gap-5 md:grid-cols-3">
            {WHAT.map(([title, bg]) => (
              <li key={title} className={cx(card, bg)}>
                <p className="font-display text-control leading-heading">{title}</p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="how" className="pb-14">
          <h2 id="how" className="pb-5 font-display text-section uppercase">Как это работает</h2>
          <ol className="grid gap-5 md:grid-cols-3">
            {STEPS.map((title, i) => (
              <li key={title} className={cx(card, "flex items-center gap-3.5 bg-card")}>
                <span className="grid size-9 flex-none place-items-center rounded-pill border-heavy border-ink bg-accent font-display text-caption">
                  {i + 1}
                </span>
                <p className="font-display text-control leading-heading">{title}</p>
              </li>
            ))}
          </ol>
          <div className="mt-8 flex justify-center">
            <a href={RAZBOR_PATH} className={cx("inline-flex", primaryButton)}>
              Загрузить фото бесплатно
            </a>
          </div>
        </section>

        <Faq />
      </main>

      <SiteFooter />
      <StructuredData />
    </div>
  );
}
