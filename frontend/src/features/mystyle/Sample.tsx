import sample from "@/features/mystyle/sample.json";
import { cx } from "@/shared/ui/styles";

/** Стрижки показаны на второй модели, оттенки на третьей: так видно, что разбор работает на разных лицах. */
const CUTS = [
  ["a-bob-french", "Французское каре с чёлкой"],
  ["a-curtain-medium", "Чёлка-шторы"],
  ["a-pixie-long-top", "Пикси с удлинённой макушкой"],
  ["a-long-layers", "Длинные слои"],
] as const;

const COLORS = [
  ["b-beige-blonde", "Бежевый блонд"],
  ["b-caramel-brown", "Карамельный каштан"],
  ["b-dark-chocolate", "Тёмный шоколад"],
] as const;

const frame = "rounded-media border-heavy border-ink bg-media object-cover shadow-pop";

/** Пример для лендинга: вымышленные женщины, картинки нарисованы тем же конвейером, что и настоящий разбор. */
function Pic({ name, alt, className }: { name: string; alt: string; className?: string }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={`/sample/${name}.webp`} alt={alt} loading="lazy" className={cx("aspect-photo w-full", frame, className)} />
  );
}

export function HeroCollage() {
  return (
    <div className="mx-auto grid w-full max-w-purchase-inner grid-cols-3 gap-4" aria-label="Пример: фото и результат">
      <figure className="col-span-2 row-span-2 -rotate-1">
        <Pic name="photo" alt="Исходное фото, вымышленная модель" />
        <figcaption className="mt-2 text-center text-caption font-extrabold uppercase">Одно фото</figcaption>
      </figure>
      <figure className="rotate-2">
        <Pic name="a-pixie-long-top" alt="Стрижка пикси на другой вымышленной модели" />
        <figcaption className="mt-2 text-center text-caption font-extrabold uppercase">Стрижка</figcaption>
      </figure>
      <figure className="-rotate-2">
        <Pic name="b-beige-blonde" alt="Бежевый блонд на третьей вымышленной модели" />
        <figcaption className="mt-2 text-center text-caption font-extrabold uppercase">Оттенок</figcaption>
      </figure>
    </div>
  );
}

export function SampleReport() {
  return (
    <section aria-labelledby="sample" className="pb-14">
      <h2 id="sample" className="pb-2 font-display text-section uppercase">Так выглядит разбор</h2>
      <p className="pb-5 text-sm font-medium text-muted">
        Пример на вымышленных моделях. У вас будет ваше лицо и ваши данные.
      </p>
      <div className="rounded-card border-heavy border-ink bg-card p-5 shadow-pop md:p-8">
        <div className="grid gap-6 md:grid-cols-3">
          <Pic name="photo" alt="Фото вымышленной модели для примера" />
          <div className="md:col-span-2">
            <div className="flex flex-wrap gap-2">
              <span className="rounded-pill border-heavy border-ink bg-yellow px-4 py-1 text-sm font-extrabold">Форма лица: овал</span>
              <span className="rounded-pill border-heavy border-ink bg-pink-soft px-4 py-1 text-sm font-extrabold">Цветотип: мягкая осень</span>
            </div>
            <p className="mt-4 font-display text-heading leading-heading">Тёплая золотистая гармония</p>
            <p className="mt-2 text-sm font-medium">
              Овал подходит почти любой длине: объём и волны подчёркивают скулы. Тёплые мягкие цвета освежают лицо.
            </p>
            <p className="mt-5 text-caption font-extrabold uppercase">Ваша палитра</p>
            <ul className="mt-2 flex flex-wrap gap-2" aria-label="Палитра цветов одежды">
              {sample.palette.map(([name, hex]) => (
                <li key={name} title={name} style={{ backgroundColor: hex }} className="size-9 rounded-pill border-control border-ink">
                  <span className="sr-only">{name}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
        <p className="mt-8 text-caption font-extrabold uppercase">4 стрижки на лице</p>
        <ul className="mt-3 grid grid-cols-2 gap-4 md:grid-cols-4">
          {CUTS.map(([name, title]) => (
            <li key={name}>
              <Pic name={name} alt={title} />
              <p className="mt-2 text-sm font-extrabold">{title}</p>
            </li>
          ))}
        </ul>
        <p className="mt-8 text-caption font-extrabold uppercase md:text-center">Оттенки волос</p>
        <ul className="mx-auto mt-3 grid grid-cols-3 gap-3 md:w-3/4 md:gap-4">
          {COLORS.map(([name, title]) => (
            <li key={name}>
              <Pic name={name} alt={title} />
              <p className="mt-2 text-caption font-extrabold leading-tight md:text-sm">{title}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
