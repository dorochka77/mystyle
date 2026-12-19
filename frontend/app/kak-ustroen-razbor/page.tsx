import type { Metadata } from "next";
import { RAZBOR_PATH } from "@/features/mystyle/Landing";
import { SiteFooter, SiteHeader } from "@/features/site/SiteMenu";
import { SITE_NAME } from "@/shared/seo";
import {
  JsonLd,
  buildArticleSchema,
  buildBreadcrumbSchema,
  buildFaqSchema,
} from "@/shared/seo/JsonLd";
import { cx, primaryButton } from "@/shared/ui/styles";

const PAGE_PATH = "/kak-ustroen-razbor";
const PAGE_TITLE = "Как устроен разбор внешности в MyFace Style — методика, ограничения и приватность";
const PAGE_DESCRIPTION =
  "Подробно и честно рассказываем, что MyFace Style анализирует по вашему фото, чем бесплатный мини-разбор отличается от полного за 200 ₽, какие есть ограничения у ИИ и как удаляются фотографии.";
const UPDATED_AT = "2026-12-19";

export const metadata: Metadata = {
  title: PAGE_TITLE,
  description: PAGE_DESCRIPTION,
  alternates: { canonical: PAGE_PATH },
  openGraph: {
    type: "article",
    locale: "ru_RU",
    url: PAGE_PATH,
    siteName: SITE_NAME,
    title: PAGE_TITLE,
    description: PAGE_DESCRIPTION,
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "Как устроен разбор в MyFace Style" }],
  },
  twitter: {
    card: "summary_large_image",
    title: PAGE_TITLE,
    description: PAGE_DESCRIPTION,
    images: ["/og.png"],
  },
};

const FAQ = [
  {
    q: "Храните ли вы биометрию лица или векторы лица из бесплатных проб?",
    a: "Нет. Для бесплатного мини-разбора мы не сохраняем и не сравниваем биометрические векторы лица. Ограничение повторных бесплатных проб работает без биометрии — по устройству, IP-адресу и дневному лимиту сервиса.",
  },
  {
    q: "Когда удаляется моё исходное фото?",
    a: "Исходное фото удаляется автоматически сразу после того, как разбор готов или окончательно не удался. Если вы загрузили фото, но не стали оформлять разбор, оно автоматически удаляется через 24 часа.",
  },
  {
    q: "Сколько хранится бесплатный мини-разбор и полный платный разбор?",
    a: "Бесплатный мини-разбор (текст и 1 образ с водяным знаком) удаляется автоматически через 7 дней. Полный разбор (текст, 8 образов и PDF) доступен в личном кабинете 30 дней, затем удаляется автоматически — скачанный PDF остаётся у вас навсегда.",
  },
  {
    q: "Гарантирует ли примерка 100% совпадение результата в салоне?",
    a: "Нет — ИИ-примерка показывает гармоничное направление длины, силуэта и оттенка на вашем лице, но не чувствует руками толщину волоса, пористость, вихры и историю прошлых окрашиваний. Лучший сценарий — показать понравившиеся 1–2 образа и текстовые рекомендации живому парикмахеру.",
  },
  {
    q: "Нужно ли скачивать приложение или регистрироваться для бесплатной пробы?",
    a: "Нет, сервис работает прямо в браузере на телефоне и компьютере. Бесплатный мини-разбор доступен сразу после загрузки фото, без обязательной регистрации и привязки карты.",
  },
];

const CARD = "rounded-card border-heavy border-ink bg-card p-5 shadow-pop";

export default function MethodologyPage() {
  const structuredData = [
    buildBreadcrumbSchema([
      { name: "Главная", path: "/" },
      { name: "Как устроен разбор", path: PAGE_PATH },
    ]),
    buildArticleSchema({
      title: "Как устроен ИИ-разбор внешности в MyFace Style",
      description: PAGE_DESCRIPTION,
      path: PAGE_PATH,
      datePublished: UPDATED_AT,
      dateModified: UPDATED_AT,
    }),
    buildFaqSchema(FAQ),
  ];

  return (
    <div className="mx-auto flex min-h-dvh max-w-site flex-col px-5 md:px-8">
      <SiteHeader logoClass="text-2xl sm:text-title" className="py-4" />

      <main className="flex-1 pb-14">
        <nav aria-label="Хлебные крошки" className="pt-2 pb-4 text-caption font-semibold text-muted">
          <ol className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <li className="inline-flex items-center gap-2">
              <a href="/" className="underline underline-offset-2 hover:text-ink">
                Главная
              </a>
            </li>
            <li className="inline-flex items-center gap-2">
              <span aria-hidden="true">/</span>
              <span className="text-ink">Как устроен разбор</span>
            </li>
          </ol>
        </nav>

        <article className="mx-auto max-w-report space-y-10">
          <header className="pb-2">
            <span className="inline-flex items-center rounded-pill border-control border-ink bg-yellow px-3.5 py-1 text-caption font-extrabold uppercase shadow-pop-sm">
              Методика и приватность
            </span>
            <h1 className="mt-4 font-display text-title leading-heading uppercase md:text-display">
              Как устроен разбор внешности в MyFace Style
            </h1>
            <p className="mt-4 text-lead leading-relaxed font-medium text-ink">
              Рассказываем без маркетинговой магии: что именно система измеряет по одной фотографии, чем бесплатный мини-разбор отличается от полного за 200 ₽, где проходят честные границы ИИ и как быстро удаляются ваши фото.
            </p>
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

          <section aria-labelledby="h-steps" className="space-y-4">
            <h2 id="h-steps" className="font-display text-section leading-heading uppercase">
              1. Что сервис анализирует по вашему фото
            </h2>
            <p className="text-body leading-relaxed font-medium text-ink">
              До запуска генерации система автоматически проверяет пригодность кадра: наличие лица в кадре, ракурс и достаточность освещения. Затем анализ идёт по трём последовательным шагам:
            </p>
            <div className="grid gap-4 md:grid-cols-3">
              <div className={cx(CARD, "bg-yellow")}>
                <p className="text-caption font-extrabold uppercase text-muted">Шаг 1</p>
                <h3 className="mt-1 font-display text-control uppercase">Пропорции и форма лица</h3>
                <p className="mt-2 text-body font-medium text-ink">
                  Оцениваются соотношение длины и ширины лица, ширина лба, скул и нижней челюсти, линия подбородка — определяется форма (овал, круг, квадрат, сердце, ромб, вытянутое) и зоны, которые стоит смягчить или подчеркнуть.
                </p>
              </div>
              <div className={cx(CARD, "bg-pink-soft")}>
                <p className="text-caption font-extrabold uppercase text-muted">Шаг 2</p>
                <h3 className="mt-1 font-display text-control uppercase">Подтон, контраст и цветотип</h3>
                <p className="mt-2 text-body font-medium text-ink">
                  Анализируется температура подтона кожи, природная контрастность между кожей, глазами и бровями, а также глубина тона по системе из 12 подтипов (Весна, Лето, Осень, Зима).
                </p>
              </div>
              <div className={cx(CARD, "bg-raised")}>
                <p className="text-caption font-extrabold uppercase text-muted">Шаг 3</p>
                <h3 className="mt-1 font-display text-control uppercase">Подбор по салонному каталогу</h3>
                <p className="mt-2 text-body font-medium text-ink">
                  Рекомендации сверяются с нашим каталогом женских стрижек и техник окрашивания, после чего нейросеть визуализирует подходящие образы на вашем лице с сохранением черт.
                </p>
              </div>
            </div>
          </section>

          <section aria-labelledby="h-compare" className="space-y-4">
            <h2 id="h-compare" className="font-display text-section leading-heading uppercase">
              2. Бесплатный мини-разбор vs полный разбор за 200 ₽
            </h2>
            <p className="text-body leading-relaxed font-medium text-ink">
              Вы можете сначала бесплатно проверить качество разбора на своём фото — и только потом решать, нужен ли полный набор образов и PDF для салона.
            </p>
            <div className="table-scroll overflow-x-auto rounded-card border-heavy border-ink bg-card shadow-pop" tabIndex={0}>
              <table className="w-full border-collapse text-left text-body">
                <thead>
                  <tr className="border-b-2 border-ink bg-yellow font-display text-caption uppercase">
                    <th className="p-4">Что входит</th>
                    <th className="p-4">Бесплатный мини-разбор (0 ₽)</th>
                    <th className="p-4">Полный разбор (200 ₽)</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="border-b border-line align-top">
                    <th scope="row" className="p-4 font-extrabold text-ink">Определение формы лица и цветотипа</th>
                    <td className="p-4 font-medium text-ink">Краткий базовый ориентир</td>
                    <td className="p-4 font-medium text-ink">Подробный разбор пропорций, подтона и контрастности</td>
                  </tr>
                  <tr className="border-b border-line align-top">
                    <th scope="row" className="p-4 font-extrabold text-ink">Примерка образов на вашем фото</th>
                    <td className="p-4 font-medium text-ink">1 сгенерированный образ с водяным знаком</td>
                    <td className="p-4 font-medium text-ink">8 разных образов без водяного знака</td>
                  </tr>
                  <tr className="border-b border-line align-top">
                    <th scope="row" className="p-4 font-extrabold text-ink">Палитра оттенков и рекомендации стилиста</th>
                    <td className="p-4 font-medium text-muted">Краткий текстовый фрагмент</td>
                    <td className="p-4 font-medium text-ink">Палитра оттенков волос, советы по длине, чёлке и укладке</td>
                  </tr>
                  <tr className="border-b border-line align-top">
                    <th scope="row" className="p-4 font-extrabold text-ink">PDF-файл для похода к парикмахеру</th>
                    <td className="p-4 font-medium text-muted">Нет</td>
                    <td className="p-4 font-medium text-ink">Да, удобно скачать и показать мастеру в салоне</td>
                  </tr>
                  <tr className="align-top">
                    <th scope="row" className="p-4 font-extrabold text-ink">Срок хранения результата</th>
                    <td className="p-4 font-medium text-ink">Автоудаление через 7 дней</td>
                    <td className="p-4 font-medium text-ink">Доступен 30 дней, затем автоудаление (PDF остаётся у вас)</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section aria-labelledby="h-limits" className="space-y-4">
            <h2 id="h-limits" className="font-display text-section leading-heading uppercase">
              3. Честные ограничения ИИ-примерки
            </h2>
            <p className="text-body leading-relaxed font-medium text-ink">
              Виртуальная примерка — сильный инструмент подготовки к салону, но не замена рукам живого парикмахера. Вот что важно учитывать заранее:
            </p>
            <ul className="list-disc space-y-2 pl-6 text-body leading-relaxed font-medium text-ink">
              <li>
                <strong>Освещение исходного фото влияет на цветотип:</strong> жёлтая вечерняя лампа или бьюти-фильтр искажают подтон кожи. Для максимальной точности снимайте кадр днём лицом к окну (подробнее в гиде{" "}
                <a href="/blog/kak-podgotovit-foto-dlya-razbora" className="underline underline-offset-2 font-bold">
                  «Как подготовить фото для разбора»
                </a>
                ).
              </li>
              <li>
                <strong>ИИ не чувствует толщину, пористость и вихры:</strong> на сгенерированном фото волосы показаны в аккуратной салонной укладке, а в жизни мастер адаптирует срез, филировку и длину чёлки под вашу реальную густоту и рост волос.
              </li>
              <li>
                <strong>История окрашиваний:</strong> переход из многолетнего тёмного красителя или хны в светлый блонд в реальном кресле колориста может потребовать нескольких бережных этапов.
              </li>
            </ul>
            <p className="text-body leading-relaxed font-medium text-ink">
              Мы подробно разобрали, как использовать примерку вместе с мастером, в статье{" "}
              <a href="/blog/pochemu-virtualnaya-primerka-otlichaetsya-ot-salona" className="underline underline-offset-2 font-bold">
                «Почему виртуальная примерка отличается от салона — и как получить максимум пользы»
              </a>
              .
            </p>
          </section>

          <section aria-labelledby="h-privacy" className="space-y-4">
            <h2 id="h-privacy" className="font-display text-section leading-heading uppercase">
              4. Приватность, хранение и удаление фотографий
            </h2>
            <p className="text-body leading-relaxed font-medium text-ink">
              Мы храним ровно минимум данных, нужный для подготовки вашего разбора, и автоматически очищаем файлы по расписанию:
            </p>
            <ul className="list-disc space-y-2 pl-6 text-body leading-relaxed font-medium text-ink">
              <li>
                <strong>Никакой биометрии лица в бесплатных пробах:</strong> мы не сохраняем и не сравниваем векторы лиц для отсечения повторных бесплатных мини-разборов — лимиты работают по устройству, IP и дневному бюджету.
              </li>
              <li>
                <strong>Исходное фото удаляется сразу после обработки:</strong> как только разбор готов (или если генерация не удалась), оригинал автоматически удаляется с сервера.
              </li>
              <li>
                <strong>Неоформленные фото живут не дольше 24 часов:</strong> если вы загрузили кадр и передумали, он автоматически стирается через сутки.
              </li>
              <li>
                <strong>Срок жизни результатов:</strong> бесплатный мини-разбор (включая картинку превью) удаляется автоматически через 7 дней; полный платный разбор доступен 30 дней, после чего также удаляется автоматически.
              </li>
              <li>
                <strong>Прозрачные документы:</strong> полный перечень используемых ИИ-моделей, порядок трансграничной передачи и права пользователя подробно описаны в{" "}
                <a href="/privacy" className="underline underline-offset-2 font-bold">
                  Политике конфиденциальности
                </a>
                .
              </li>
            </ul>
          </section>

          <section aria-labelledby="h-faq" className="space-y-4">
            <h2 id="h-faq" className="font-display text-section leading-heading uppercase">
              Частые вопросы
            </h2>
            <div className="grid gap-4 md:grid-cols-2">
              {FAQ.map((item) => (
                <details key={item.q} className={CARD}>
                  <summary className="flex min-h-11 cursor-pointer items-center py-1 font-extrabold">
                    {item.q}
                  </summary>
                  <p className="mt-2 text-body leading-relaxed font-medium text-ink">{item.a}</p>
                </details>
              ))}
            </div>
          </section>

          <section aria-labelledby="h-related" className="space-y-4">
            <h2 id="h-related" className="font-display text-section leading-heading uppercase">
              Полезные разделы
            </h2>
            <div className="grid gap-4 sm:grid-cols-2">
              {[
                ["/podbor-strizhki-po-foto", "Подбор стрижки по фото", "Примерьте подходящие длины и силуэты на своём лице."],
                ["/primerka-cveta-volos", "Примерка цвета волос", "Проверьте тёплые и холодные оттенки рядом со своим тоном кожи."],
                ["/blog/kak-podgotovit-foto-dlya-razbora", "Как подготовить фото", "7 простых правил света и ракурса для точного разбора."],
                ["/blog/chto-skazat-parikmaheru", "Что сказать парикмахеру", "Шпаргалка по разговору с мастером перед первым срезом."],
              ].map(([href, title, desc]) => (
                <a
                  key={href}
                  href={href}
                  className={cx(CARD, "block transition-colors hover:bg-highlight")}
                >
                  <p className="font-display text-control uppercase text-ink">{title}</p>
                  <p className="mt-1.5 text-body font-medium text-muted">{desc}</p>
                </a>
              ))}
            </div>
          </section>

          <aside className="rounded-card border-heavy border-ink bg-yellow p-6 shadow-pop md:p-8">
            <h2 className="font-display text-heading leading-heading uppercase">
              Готовы проверить разбор на своём фото?
            </h2>
            <p className="mt-3 max-w-2xl text-body font-medium">
              Загрузите одно фото при дневном свете — начните с бесплатного мини-разбора и при желании откройте полный разбор на 8 образов с PDF за 200 ₽.
            </p>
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
        </article>
      </main>

      <SiteFooter />
      <JsonLd data={structuredData} />
    </div>
  );
}
