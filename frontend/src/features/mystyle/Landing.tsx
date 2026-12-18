import { SiteFooter, SiteHeader } from "@/features/site/SiteMenu";
import { Faq, StructuredData } from "@/features/mystyle/Faq";
import { HeroCollage, SampleReport } from "@/features/mystyle/Sample";
import { cx, primaryButton } from "@/shared/ui/styles";

export const RAZBOR_PATH = "/s/razbor";

const HERO_INCLUDED = [
  "8 образов со стрижками на вашем фото",
  "Оттенки волос и техника окрашивания",
  "Цветотип и палитра одежды",
  "PDF на A4 для мастера",
] as const;

const WHAT = [
  ["8 образов на вашем лице", "Стрижка, модное окрашивание и лёгкий дневной макияж, нарисованные на вашем фото.", "bg-yellow"],
  ["Фраза для мастера", "К каждому образу: техника, оттенок и стрижка. Покажите парикмахеру и не объясняйте на пальцах.", "bg-pink-soft"],
  ["Цветотип и палитра", "Один из 12 цветотипов и цвета, которые освежают лицо.", "bg-raised"],
  ["Форма лица", "Определяем по фото и объясняем, какие длины и линии вам идут.", "bg-peach"],
  ["Гайд по макияжу", "Оттенки под ваш цветотип и схема нанесения под форму лица.", "bg-sky"],
  ["PDF на A4", "Весь разбор одним файлом: сохранить, распечатать, показать мастеру.", "bg-lilac"],
] as const;

const STEPS = [
  ["Загрузите одно фото", "Лицо крупно и целиком в кадре, без фильтров."],
  ["Получите бесплатный мини-разбор", "Форма лица, цветотип, палитра и 1 образ на вашем фото сразу после проверки."],
  ["Откройте полный разбор за 200 ₽", "Все 8 образов без водяных знаков, оттенки волос, макияж и PDF на A4."],
] as const;

const card = "rounded-card border-heavy border-ink p-5 shadow-pop";

export function Landing() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-site flex-col px-5 md:px-8">
      <SiteHeader logoClass="text-2xl sm:text-title" className="py-4" />

      <main className="flex-1">
        <section className="grid items-center gap-10 pt-6 pb-12 lg:grid-cols-hero lg:pt-12 lg:pb-16">
          <div className="min-w-0">
            <p className="eyebrow">Персональный разбор по одной фотографии</p>
            <h1 className="mt-3 max-w-3xl font-display text-hero-mobile leading-hero uppercase lg:text-hero">
              Какие <span className="whitespace-nowrap rounded-media bg-pop px-2 py-0.5">стрижки</span> и <span className="whitespace-nowrap rounded-media bg-pop px-2 py-0.5">окрашивания</span>{" "}
              <span className="whitespace-nowrap">идут именно вам</span>
            </h1>
            <p className="mt-5 text-lead font-semibold md:max-w-intro">
              Загрузите одно фото и сначала получите <b className="font-extrabold">бесплатный мини-разбор</b>: форму лица, цветотип, палитру и 1 образ для примера.
            </p>

            <div className="mt-5 rounded-card border-heavy border-ink bg-card p-5 shadow-pop">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
                    Полный разбор
                  </p>
                  <p className="mt-1 font-display text-section leading-heading">
                    Всё, что идёт именно вам
                  </p>
                </div>
                <div className="inline-flex shrink-0 -rotate-3 items-baseline gap-0.5 rounded-media border-heavy border-ink bg-yellow px-4 py-1.5 font-display shadow-pop-sm">
                  <span className="text-feature leading-none">200</span>
                  <span className="text-section leading-none">₽</span>
                </div>
              </div>
              <ul className="mt-4 grid gap-2 text-sm font-semibold sm:grid-cols-2" aria-label="Состав полного разбора">
                {HERO_INCLUDED.map((item) => (
                  <li key={item} className="flex items-start gap-2">
                    <span aria-hidden className="mt-1.5 inline-block size-2 flex-none rounded-full bg-ink" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="flex justify-center lg:justify-start">
              <a href={RAZBOR_PATH} className={cx("mt-6 inline-flex items-center gap-3", primaryButton)}>
                Попробовать бесплатно
              </a>
            </div>
            <p className="mt-3 text-center text-caption font-medium text-muted lg:text-left">
              Сначала бесплатный мини-разбор, оплата 200 ₽ только за полный результат. Исходное фото удаляем после обработки.
            </p>
          </div>
          <HeroCollage />
        </section>

        <SampleReport />

        <section aria-labelledby="what" className="pb-12">
          <h2 id="what" className="pb-5 font-display text-section uppercase">Что вы получите</h2>
          <ul className="grid gap-5 md:grid-cols-3">
            {WHAT.map(([title, text, bg]) => (
              <li key={title} className={cx(card, bg)}>
                <p className="font-extrabold">{title}</p>
                <p className="mt-1 text-sm font-medium">{text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="how" className="pb-14">
          <h2 id="how" className="pb-5 font-display text-section uppercase">Как это работает</h2>
          <ol className="grid gap-5 md:grid-cols-3">
            {STEPS.map(([title, text], i) => (
              <li key={title} className={cx(card, "flex gap-3 bg-card")}>
                <span className="grid size-9 flex-none place-items-center rounded-pill border-heavy border-ink bg-accent font-display text-caption">
                  {i + 1}
                </span>
                <div>
                  <p className="font-extrabold">{title}</p>
                  <p className="mt-1 text-sm font-medium">{text}</p>
                </div>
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
