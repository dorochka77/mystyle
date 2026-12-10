import { SiteFooter, SiteHeader } from "@/features/site/SiteMenu";
import { Faq, StructuredData } from "@/features/mystyle/Faq";
import { HeroCollage, SampleReport } from "@/features/mystyle/Sample";
import { cx, primaryButton } from "@/shared/ui/styles";

export const RAZBOR_PATH = "/s/razbor";

const WHAT = [
  ["8 образов на вашем лице", "Стрижка, модное окрашивание и лёгкий дневной макияж, нарисованные на вашем фото.", "bg-yellow"],
  ["Фраза для мастера", "К каждому образу: техника, оттенок и стрижка. Покажите парикмахеру и не объясняйте на пальцах.", "bg-pink-soft"],
  ["Цветотип и палитра", "Один из 12 цветотипов и цвета, которые освежают лицо.", "bg-mint"],
  ["Форма лица", "Определяем по фото и объясняем, какие длины и линии вам идут.", "bg-peach"],
  ["Гайд по макияжу", "Оттенки под ваш цветотип и схема нанесения под форму лица.", "bg-sky"],
  ["PDF на A4", "Весь разбор одним файлом: сохранить, распечатать, показать мастеру.", "bg-lilac"],
] as const;

const STEPS = [
  ["Загрузите одно фото", "Лицом к окну, при дневном свете, без фильтров."],
  // Временно для модерации магазина Robokassa; после подтверждения вернуть «Цену покажем на шаге оплаты».
  ["Оплатите разбор", "Стоимость — 199 ₽. Результат открывается только после оплаты."],
  ["Получите разбор", "Обычно это несколько минут. Страница обновится сама."],
] as const;

const card = "rounded-card border-heavy border-ink p-5 shadow-pop";

export function Landing() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-site flex-col px-5 md:px-8">
      <SiteHeader logoClass="text-title" className="py-4" />

      <main className="flex-1">
        <section className="grid items-center gap-10 pt-6 pb-12 lg:grid-cols-hero lg:pt-12 lg:pb-16">
          <div className="min-w-0">
          <p className="eyebrow">Персональный разбор по одной фотографии</p>
          <h1 className="mt-3 max-w-3xl font-display text-hero-mobile leading-hero uppercase lg:text-hero">
            Какие <span className="whitespace-nowrap rounded-media bg-pop px-2 py-0.5">стрижки</span> и <span className="whitespace-nowrap rounded-media bg-pop px-2 py-0.5">окрашивания</span>{" "}
            <span className="whitespace-nowrap">идут именно вам</span>
          </h1>
          <p className="mt-5 text-lead font-semibold md:max-w-intro">
            Одно фото, и вы видите себя в 8 образах: стрижка, модный цвет и лёгкий макияж.
          </p>
          <div className="flex justify-center lg:justify-start">
            <a href={RAZBOR_PATH} className={cx("mt-6 inline-flex items-center gap-3", primaryButton)}>
              Сделать разбор
            </a>
          </div>
          <p className="mt-3 text-center text-caption font-medium text-muted lg:text-left">
            Разбор — 199 ₽. Результат откроется после оплаты. Исходное фото удаляем после обработки.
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
              Загрузить фото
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
