import sample from "@/features/mystyle/sample.json";
import { cx } from "@/shared/ui/styles";

const frame = "rounded-media border-heavy border-ink bg-media object-cover shadow-pop";

/** Пример для лендинга: вымышленная женщина, образы нарисованы тем же конвейером, что и настоящий разбор. */
function Pic({ name, alt, className }: { name: string; alt: string; className?: string }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={`/sample/${name}.webp`} alt={alt} loading="lazy" className={cx("aspect-photo w-full", frame, className)} />
  );
}

const looks = sample.looks;
const featured = looks[sample.featured] ?? looks[0];

export function HeroCollage() {
  const [a, b] = [looks[sample.hero[0] ?? 0], looks[sample.hero[1] ?? 1]];
  return (
    <div className="mx-auto grid w-full min-w-0 max-w-purchase-inner grid-cols-3 gap-4" aria-label="Пример: фото и образы">
      <figure className="col-span-2 row-span-2 -rotate-1">
        <Pic name="now" alt="Исходное фото, вымышленная модель" />
        <figcaption className="mt-2 text-center text-caption font-extrabold uppercase">Одно фото</figcaption>
      </figure>
      {[a, b].map(
        (l, i) =>
          l && (
            <figure key={l.img} className={i ? "-rotate-2" : "rotate-2"}>
              <Pic name={l.img} alt={`Образ: ${l.title}`} />
              <figcaption className="mt-2 text-center text-caption font-extrabold uppercase">Образ {i + 1}</figcaption>
            </figure>
          ),
      )}
    </div>
  );
}

export function SampleReport() {
  return (
    <section aria-labelledby="sample" className="pb-14">
      <h2 id="sample" className="pb-2 font-display text-section uppercase">Так выглядит разбор</h2>
      <p className="pb-5 text-sm font-medium text-muted">
        Пример на вымышленной модели. У вас будет ваше лицо и ваши данные.
      </p>
      <div className="rounded-card border-heavy border-ink bg-card p-5 shadow-pop md:p-8">
        <div className="flex flex-wrap gap-2">
          <span className="rounded-pill border-heavy border-ink bg-yellow px-4 py-1 text-sm font-extrabold">
            Форма лица: {sample.face}
          </span>
          <span className="rounded-pill border-heavy border-ink bg-pink-soft px-4 py-1 text-sm font-extrabold">
            Цветотип: {sample.colorType}
          </span>
        </div>
        <p className="mt-6 text-caption font-extrabold uppercase">Сейчас и {looks.length} образов</p>
        <ul className="mt-3 grid grid-cols-3 gap-3 md:gap-4" aria-label="Сетка образов">
          <li className="relative">
            <Pic name="now" alt="Сейчас" />
            <span className="absolute left-2 top-2 rounded-pill border-2 border-ink bg-card px-2 text-xs font-extrabold">Сейчас</span>
          </li>
          {looks.map((l, i) => (
            <li key={l.img} className="relative">
              <Pic name={l.img} alt={`Образ ${i + 1}: ${l.title}`} />
              <span className="absolute left-2 top-2 rounded-pill border-2 border-ink bg-pop px-2 text-xs font-extrabold">{i + 1}</span>
            </li>
          ))}
        </ul>

        {featured && (
          <div className="mt-8 grid gap-6 md:grid-cols-5">
            <Pic name={featured.img} alt={`Образ крупно: ${featured.title}`} className="md:col-span-2" />
            <div className="md:col-span-3">
              <p className="text-caption font-extrabold uppercase text-muted">Каждый образ расписан</p>
              <p className="mt-2 font-display text-heading leading-heading">{featured.title}</p>
              <p className="mt-2 flex gap-2" aria-hidden>
                {featured.dots.map((c) => (
                  <span key={c} className="size-8 rounded-pill border-control border-ink" style={{ backgroundColor: c }} />
                ))}
              </p>
              <p className="mt-3 text-sm font-medium">{featured.text}</p>
              <p className="mt-4 rounded-media border-heavy border-ink bg-yellow px-4 py-3 text-sm font-medium">
                <b>Скажи мастеру:</b> {featured.master}
              </p>
              <p className="mt-6 text-caption font-extrabold uppercase">Ваша палитра</p>
              <ul className="mt-2 flex flex-wrap gap-2" aria-label="Палитра цветов одежды">
                {sample.palette.map(([name, hex]) => (
                  <li key={name} title={name} style={{ backgroundColor: hex }} className="size-9 rounded-pill border-control border-ink">
                    <span className="sr-only">{name}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
