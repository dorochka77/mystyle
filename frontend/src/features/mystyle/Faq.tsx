import { SITE_DESCRIPTION, SITE_NAME, SITE_URL } from "@/shared/seo";

export const FAQ = [
  [
    "Как подобрать стрижку по форме лица?",
    "Загрузите одно фото лицом в камеру. Мы определим форму лица, объясним, какие длины и линии вам идут, и покажем 8 образов со стрижкой прямо на вашем фото.",
  ],
  [
    "Как узнать свой цветотип по фото?",
    "Сделайте снимок при дневном свете, без фильтров. Разбор относит вас к одному из 12 цветотипов и подбирает палитру: оттенки волос, одежды и макияжа, которые освежают лицо.",
  ],
  [
    "Можно ли примерить окрашивание онлайн?",
    "Да. В каждом из 8 образов есть стрижка, модное окрашивание и лёгкий дневной макияж, нарисованные на вашем лице. К образу прилагается фраза для мастера: техника, оттенок и стрижка.",
  ],
  [
    "Сколько стоит разбор и сколько ждать?",
    "Разбор стоит 199 ₽. Обычно он готов за несколько минут, результат открывается после оплаты и приходит на почту в PDF.",
  ],
  [
    "Что будет с моим фото?",
    "Фото нужно только для разбора. Исходный снимок удаляем после обработки.",
  ],
  [
    "Это заменит стилиста?",
    "Нет, это подсказка, с которой удобно прийти к мастеру. Образы на фото показывают идею, а в жизни результат зависит от ваших волос и работы мастера.",
  ],
] as const;

const card = "rounded-card border-heavy border-ink bg-card p-5 shadow-pop";

export function Faq() {
  return (
    <section aria-labelledby="faq" className="pb-14">
      <h2 id="faq" className="pb-5 font-display text-section uppercase">Вопросы и ответы</h2>
      <div className="grid gap-5 md:grid-cols-2">
        {FAQ.map(([q, a]) => (
          <details key={q} className={card}>
            <summary className="cursor-pointer font-extrabold">{q}</summary>
            <p className="mt-2 text-sm font-medium">{a}</p>
          </details>
        ))}
      </div>
    </section>
  );
}

export function StructuredData() {
  const data = [
    {
      "@context": "https://schema.org",
      "@type": "WebSite",
      name: SITE_NAME,
      url: SITE_URL,
      inLanguage: "ru",
    },
    {
      "@context": "https://schema.org",
      "@type": "Service",
      name: "Разбор лица и стиля по фото",
      serviceType: "Подбор стрижки, окрашивания и цветотипа по фотографии",
      description: SITE_DESCRIPTION,
      url: SITE_URL,
      provider: { "@type": "Organization", name: SITE_NAME, url: SITE_URL },
      areaServed: "RU",
      offers: { "@type": "Offer", price: "199", priceCurrency: "RUB", url: SITE_URL },
    },
    {
      "@context": "https://schema.org",
      "@type": "FAQPage",
      mainEntity: FAQ.map(([q, a]) => ({
        "@type": "Question",
        name: q,
        acceptedAnswer: { "@type": "Answer", text: a },
      })),
    },
  ];
  return (
    <script
      type="application/ld+json"
      // JSON собирается из наших констант, пользовательского ввода тут нет.
      dangerouslySetInnerHTML={{ __html: JSON.stringify(data).replace(/</g, "\\u003c") }}
    />
  );
}
