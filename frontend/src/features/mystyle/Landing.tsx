import { SiteFooter, SiteMenu } from "@/features/site/SiteMenu";
import { Logo } from "@/shared/ui/Logo";
import { HeroCollage, SampleReport } from "@/features/mystyle/Sample";
import { cx, primaryButton } from "@/shared/ui/styles";

export const RAZBOR_PATH = "/s/razbor";

const WHAT = [
  ["Форма лица", "Определяем по точкам лица и объясняем, что вам идёт.", "bg-yellow"],
  ["Цветотип", "Один из 12 с палитрой цветов, которые освежают лицо.", "bg-pink-soft"],
  ["4 стрижки на вашем лице", "Нарисованы на вашем фото, а не на чужой модели.", "bg-mint"],
  ["Стрижки в 3 оттенках", "Каждая стрижка в каждом оттенке, который вам идёт.", "bg-peach"],
  ["Одежда и аксессуары", "Вырезы, серьги, очки и цвета, с которыми вы выглядите лучше.", "bg-sky"],
  ["PDF на A4", "Весь разбор одним файлом: сохранить, распечатать, показать парикмахеру.", "bg-lilac"],
] as const;

const STEPS = [
  ["Загрузите одно фото", "Лицом к окну, при дневном свете, без фильтров."],
  ["Оплатите разбор", "Цену покажем на шаге оплаты. Результат открывается только после оплаты."],
  ["Получите разбор", "Обычно это несколько минут. Страница обновится сама."],
] as const;

const card = "rounded-card border-heavy border-ink p-5 shadow-pop";

export function Landing() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-site flex-col px-5 md:px-8">
      <header className="relative z-10 flex items-center justify-between py-5 text-sm font-semibold">
        <a href="/" className="text-title"><Logo /></a>
        <SiteMenu />
      </header>

      <main className="flex-1">
        <section className="grid items-center gap-10 pt-6 pb-12 md:grid-cols-2 md:pt-12 md:pb-16">
          <div>
          <p className="eyebrow">Персональный разбор по одной фотографии</p>
          <h1 className="mt-3 max-w-3xl font-display text-feature leading-hero uppercase md:text-hero">
            Какие <span className="rounded-media bg-pop px-2 py-0.5 box-decoration-clone">стрижки и цвета</span> идут именно вам
          </h1>
          <p className="mt-5 text-lead font-semibold md:max-w-intro">
            Загрузите одно фото и получите разбор с картинками: стрижки показаны на вашем лице.
            Для женщин и мужчин.
          </p>
          <div className="flex justify-center md:justify-start">
            <a href={RAZBOR_PATH} className={cx("mt-6 inline-flex items-center gap-3", primaryButton)}>
              Сделать разбор
            </a>
          </div>
          <p className="mt-3 text-center text-caption font-medium text-muted md:text-left">
            Результат откроется после оплаты. Исходное фото удаляем после обработки.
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
      </main>

      <SiteFooter />
    </div>
  );
}
