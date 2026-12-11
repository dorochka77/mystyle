export type Swatch = { name: string; hex: string };

/** Полоса цветов: сплошные ленты по 3 плашки (4, если цветов всего 4), подпись под каждой плашкой. */
export function Palette({ label, colors, small = false }: { label: string; colors: Swatch[]; small?: boolean }) {
  const per = colors.length <= 4 ? colors.length : 3;
  const rows = Array.from({ length: Math.ceil(colors.length / per) }, (_, k) => colors.slice(k * per, k * per + per));
  return (
    <div className={small ? "mt-5" : "mt-3"}>
      <p className="text-sm font-bold">{label}</p>
      <ul className="mt-2 grid gap-2" aria-label={label}>
        {rows.map((row, r) => (
          <li key={r} className="flex">
            {row.map((c, i) => (
              <div key={i} className="min-w-0 flex-1">
                <span
                  className={`block border-y-2 border-ink ${small ? "h-8" : "h-12"} ${
                    i === 0 ? "rounded-l-media border-l-2" : ""
                  } ${i === row.length - 1 ? "rounded-r-media border-r-2" : ""}`}
                  style={{ backgroundColor: c.hex }}
                />
                <span className="mt-1 block break-words px-0.5 text-center text-xs leading-tight text-muted hyphens-auto">
                  {c.name}
                </span>
              </div>
            ))}
            {Array.from({ length: per - row.length }, (_, k) => (
              <div key={`pad${k}`} className="flex-1" aria-hidden />
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}
