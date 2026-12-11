/** Накидка под подбородком: у квадрата drape с бэкенда подбородок на 64% высоты, как в PDF. */
const CAPE = "M0,68 C22,68 34,75 50,75 C66,75 78,68 100,68 L100,100 L0,100Z";

export type DrapeColor = { name: string; hex: string };

/** Её лицо в накидке каждого цвета: так стилисты прикладывают ткань к лицу. */
export function Drapes({ src, colors, small = false }: { src: string; colors: DrapeColor[]; small?: boolean }) {
  return (
    <ul className={`mt-3 grid gap-x-2 gap-y-3 ${small ? "grid-cols-4" : "grid-cols-3"}`}>
      {colors.map((c, i) => (
        <li key={i} className="text-center text-xs font-bold leading-tight">
          <div className="relative aspect-square overflow-hidden rounded-media border-2 border-ink bg-media">
            {/* eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie */}
            <img src={src} alt="" className="absolute inset-0 size-full object-cover" />
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden className="absolute inset-0 size-full">
              <defs>
                <linearGradient id={`fold-${small ? "n" : "y"}${i}`} x1="0" x2="1">
                  <stop offset="0" stopColor="black" stopOpacity=".18" />
                  <stop offset=".5" stopColor="white" stopOpacity=".12" />
                  <stop offset="1" stopColor="black" stopOpacity=".18" />
                </linearGradient>
              </defs>
              <path d={CAPE} fill={c.hex} />
              <path d={CAPE} fill={`url(#fold-${small ? "n" : "y"}${i})`} />
            </svg>
          </div>
          <span className="mt-1.5 block">{c.name}</span>
        </li>
      ))}
    </ul>
  );
}
