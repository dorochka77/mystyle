import { SiteFooter, SiteMenu } from "@/features/site/SiteMenu";
import { Logo } from "@/shared/ui/Logo";
import { cx, primaryButton } from "@/shared/ui/styles";

export const RAZBOR_PATH = "/s/razbor";

const WHAT = [
  ["Форма лица", "Определяем по точкам лица и объясняем, что вам идёт."],
  ["Цветотип", "Один из 12 с палитрой цветов, которые освежают лицо."],
  ["Стрижки на вашем лице", "Четыре варианта, нарисованные на вашем фото, а не на чужой модели."],
  ["Оттенки волос", "Три оттенка, которые видно друг от друга и от вашего цвета."],
  ["Одежда и аксессуары", "Вырезы, серьги, очки и цвета, с которыми вы выглядите лучше."],
  ["PDF на A4", "Весь разбор одним файлом: сохранить, распечатать, показать парикмахеру."],
] as const;

const STEPS = [
  ["Загрузите одно фото", "Лицом к окну, при дневном свете, без фильтров."],
  ["Оплатите 199 ₽", "Результат открывается только после оплаты."],
  ["Получите разбор", "Обычно это несколько минут. Страница обновится сама."],
] as const;

export function Landing() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-site flex-col px-5 md:px-8">
      <header className="relative z-10 flex items-center justify-between py-5 text-sm font-semibold">
        <a href="/" className="text-lead"><Logo /></a>
        <SiteMenu />
      </header>

      <main className="flex-1">
        <section className="pt-6 pb-10 md:pt-12 md:pb-14">
          <p className="eyebrow">Персональный разбор по одной фотографии</p>
          <h1 className="mt-3 font-display text-display leading-heading md:text-hero">
            Узнайте, какие стрижки, цвета и оттенки идут именно вам
          </h1>
          <p className="mt-4 text-base leading-normal text-muted md:mt-6 md:max-w-intro">
            Загрузите одно фото и получите разбор с картинками: стрижки показаны на вашем лице.
            Для женщин и мужчин.
          </p>
          <a href={RAZBOR_PATH} className={cx("mt-8 inline-flex items-center gap-3", primaryButton)}>
            Сделать разбор за 199 ₽
          </a>
          <p className="mt-3 text-caption text-muted">
            Результат откроется после оплаты. Исходное фото удаляем после обработки.
          </p>
        </section>

        <section aria-labelledby="what" className="border-t border-line pt-6 pb-10">
          <h2 id="what" className="pb-4 font-display text-section">Что внутри</h2>
          <ul className="grid gap-5 md:grid-cols-3">
            {WHAT.map(([title, text]) => (
              <li key={title}>
                <p className="font-semibold">{title}</p>
                <p className="mt-0.5 text-sm text-muted">{text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="how" className="border-t border-line pt-6 pb-12">
          <h2 id="how" className="pb-4 font-display text-section">Как это работает</h2>
          <ol className="grid gap-4 md:grid-cols-3 md:gap-8">
            {STEPS.map(([title, text], i) => (
              <li key={title} className="flex gap-3">
                <span className="grid size-7 flex-none place-items-center rounded-pill border-control border-ink text-caption font-semibold">
                  {i + 1}
                </span>
                <div>
                  <p className="font-semibold">{title}</p>
                  <p className="mt-0.5 text-sm text-muted">{text}</p>
                </div>
              </li>
            ))}
          </ol>
          <a href={RAZBOR_PATH} className={cx("mt-8 inline-flex", primaryButton)}>
            Загрузить фото
          </a>
        </section>
      </main>

      <SiteFooter />
    </div>
  );
}
