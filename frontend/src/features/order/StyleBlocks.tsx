/** Образы и гайд по макияжу в разборе. Рисунки те же, что в PDF (backend pdf_style.py). */

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (typeof v === "object" && v !== null ? (v as Obj) : {});
const list = (v: unknown): Obj[] => (Array.isArray(v) ? v.map(obj) : []);
const text = (v: unknown): string => (typeof v === "string" ? v : "");
const hex = (v: unknown): string => {
  const s = text(v);
  return /^#[0-9a-fA-F]{6}$/.test(s) ? s : "silver";
};

const INK = "currentColor";

const GARMENT: Record<string, string> = {
  top: "M30 14 L42 10 Q50 18 58 10 L70 14 L90 32 L80 44 L72 38 L72 90 L28 90 L28 38 L20 44 L10 32 Z",
  shirt: "M30 12 L44 8 L50 20 L56 8 L70 12 L88 40 L78 46 L72 36 L72 92 L28 92 L28 36 L22 46 L12 40 Z",
  jacket: "M28 10 L44 8 L50 40 L56 8 L72 10 L90 30 L84 94 L60 94 L50 40 L40 94 L16 94 L10 30 Z",
  pants: "M28 6 H72 L78 94 H56 L50 34 L44 94 H22 Z",
  skirt: "M32 10 H68 L86 90 Q50 98 14 90 Z",
  dress: "M38 6 L44 6 Q50 14 56 6 L62 6 L64 30 L58 40 L84 94 H16 L42 40 L36 30 Z",
  shoes:
    "M10 62 Q12 44 26 46 L38 56 Q60 60 70 66 Q78 72 74 78 H12 Z M40 72 Q46 60 60 62 L72 70 Q92 74 90 84 H40 Z",
  bag: "M18 38 H82 V76 Q82 86 72 86 H28 Q18 86 18 76 Z",
  scarf:
    "M20 20 Q50 40 80 20 L74 34 Q50 52 26 34 Z M40 42 L34 90 H48 L52 46 M56 44 L62 86 H74 L64 40",
};

const FACE: Record<string, string> = {
  oval: "M60 18 C88 18 104 44 104 76 C104 112 84 134 60 134 C36 134 16 112 16 76 C16 44 32 18 60 18 Z",
  round: "M60 22 C92 22 108 46 108 78 C108 110 88 132 60 132 C32 132 12 110 12 78 C12 46 28 22 60 22 Z",
  square: "M24 30 Q24 18 40 18 H80 Q96 18 96 30 V104 Q96 124 78 130 Q60 136 42 130 Q24 124 24 104 Z",
  heart: "M60 22 C96 16 108 42 104 70 C100 100 78 126 60 136 C42 126 20 100 16 70 C12 42 24 16 60 22 Z",
  diamond: "M60 14 C76 18 86 34 104 70 C96 104 78 128 60 136 C42 128 24 104 16 70 C34 34 44 18 60 14 Z",
  oblong: "M60 12 C84 12 98 32 98 66 V94 C98 120 82 138 60 138 C38 138 22 120 22 94 V66 C22 32 36 12 60 12 Z",
};

function Garment({ kind, color }: { kind: string; color: string }) {
  return (
    <svg viewBox="0 0 100 100" aria-hidden className="w-full text-ink">
      {kind === "shirt" && <path d="M50 20 V92" stroke={INK} strokeWidth="2" />}
      {kind === "bag" && (
        <path d="M34 40 Q34 16 50 16 Q66 16 66 40" fill="none" stroke={INK} strokeWidth="3" />
      )}
      <path
        d={GARMENT[kind] ?? GARMENT.top}
        fill={color}
        stroke={INK}
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-6 break-inside-avoid rounded-card border-heavy border-ink bg-card p-5 shadow-pop">
      <h2 className="font-display text-section uppercase leading-heading">{title}</h2>
      {children}
    </section>
  );
}

export function Outfits({ outfits }: { outfits: unknown }) {
  const items = list(outfits);
  if (items.length === 0) return null;
  return (
    <Section title="Ваши образы">
      <p className="mt-2 text-sm text-muted">
        Три сочетания из вашей палитры. Это схема цветов: фасон выбирайте по форме лица и своему стилю.
      </p>
      <ul className="mt-4 grid gap-4 md:grid-cols-3">
        {items.map((o) => {
          const things = list(o.items);
          const colors = [...new Map(things.map((t) => [text(t.color), hex(t.hex)])).entries()];
          return (
            <li key={text(o.id)} className="min-w-0 break-inside-avoid rounded-media border-2 border-ink p-3">
              <span className="eyebrow">{text(o.occasion)}</span>
              <p className="mt-2 font-display font-extrabold">{text(o.title)}</p>
              <ul className="mt-2 grid grid-cols-3 gap-1 rounded-media border-2 border-ink bg-raised p-2">
                {things.map((t, i) => (
                  <li key={i} title={`${text(t.name)}: ${text(t.color)}`}>
                    <Garment kind={text(t.kind)} color={hex(t.hex)} />
                    <span className="sr-only">{`${text(t.name)}, ${text(t.color).toLowerCase()}`}</span>
                  </li>
                ))}
              </ul>
              <ul className="mt-3 space-y-1 text-xs" aria-label="Цвета образа">
                {colors.map(([name, c]) => (
                  <li key={name} className="flex items-center gap-2">
                    <span aria-hidden className="size-4 rounded-pill border-2 border-ink" style={{ backgroundColor: c }} />
                    {name}
                  </li>
                ))}
              </ul>
              <p className="mt-3 min-w-0 break-words hyphens-auto rounded-media border-2 border-ink bg-lilac p-3 text-sm">{text(o.why)}</p>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}

function FaceSketch({ shape, shades }: { shape: string; shades: Obj[] }) {
  const pick = (zone: string, i = 0) => {
    const cols = list(shades.find((z) => text(z.id) === zone)?.colors);
    const c = cols[Math.min(i, cols.length - 1)];
    return c ? hex(c.hex) : "silver";
  };
  const label = { fontSize: 9, fontWeight: 700, fill: INK };
  return (
    <svg viewBox="0 0 120 150" aria-hidden className="w-32 flex-none text-ink">
      <path d={FACE[shape] ?? FACE.oval} fill={pick("base")} stroke={INK} strokeWidth="2.5" />
      <path d="M32 58 Q42 50 52 56" stroke={pick("brows")} strokeWidth="4" fill="none" strokeLinecap="round" />
      <path d="M68 56 Q78 50 88 58" stroke={pick("brows")} strokeWidth="4" fill="none" strokeLinecap="round" />
      <ellipse cx="43" cy="68" rx="8" ry="4" fill={pick("eyes")} opacity=".8" />
      <ellipse cx="77" cy="68" rx="8" ry="4" fill={pick("eyes")} opacity=".8" />
      <ellipse cx="34" cy="90" rx="10" ry="6" fill={pick("blush")} opacity=".75" />
      <ellipse cx="86" cy="90" rx="10" ry="6" fill={pick("blush")} opacity=".75" />
      <path d="M24 82 Q28 102 40 114" stroke={pick("brows")} strokeWidth="5" opacity=".3" fill="none" />
      <path d="M96 82 Q92 102 80 114" stroke={pick("brows")} strokeWidth="5" opacity=".3" fill="none" />
      <path d="M48 108 Q60 117 72 108 Q60 103 48 108" fill={pick("lips")} stroke={INK} strokeWidth="1.5" />
      <text x="54" y="47" style={label}>1</text>
      <text x="4" y="94" style={label}>2</text>
      <text x="104" y="114" style={label}>3</text>
      <text x="58" y="129" style={label}>4</text>
    </svg>
  );
}

export function Makeup({ makeup, faceShape }: { makeup: unknown; faceShape: unknown }) {
  const mk = obj(makeup);
  const shades = list(mk.shades);
  if (shades.length === 0) return null;
  const face = obj(faceShape);
  return (
    <Section title="Гайд по макияжу">
      <div className="mt-3 grid gap-6 md:grid-cols-2">
        <div>
          <h3 className="font-display font-extrabold">Ваши оттенки</h3>
          <ul>
            {shades.map((z) => (
              <li key={text(z.id)} className="flex items-center justify-between gap-3 border-b-2 border-dashed border-ink/20 py-2">
                <div>
                  <p className="font-semibold">{text(z.name)}</p>
                  <p className="text-xs text-muted">{text(z.note)}</p>
                </div>
                <ul className="flex flex-none gap-1" aria-label={text(z.name)}>
                  {list(z.colors).map((c, i) => (
                    <li key={i} title={text(c.name)} className="size-7 rounded-pill border-2 border-ink" style={{ backgroundColor: hex(c.hex) }}>
                      <span className="sr-only">{text(c.name)}</span>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="font-display font-extrabold">Куда наносить</h3>
          <p className="mt-1 text-sm text-muted">
            Форма лица: {text(face.name).toLowerCase()}. {text(mk.goal)}
          </p>
          <div className="mt-3 flex items-start gap-3">
            <FaceSketch shape={text(face.id)} shades={shades} />
            <ol className="space-y-1 text-sm">
              {list(mk.placement).map((p, i) => (
                <li key={i}>
                  <b>{`${i + 1}. ${text(p.name)}:`}</b> {text(p.text)}
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
      <ul className="mt-5 grid gap-4 md:grid-cols-3">
        {list(mk.looks).map((lk) => (
          <li key={text(lk.id)} className="min-w-0 break-inside-avoid rounded-media border-2 border-ink p-3">
            <p className="font-display font-extrabold">{text(lk.title)}</p>
            <ol className="mt-2 min-w-0 list-decimal space-y-1 break-words hyphens-auto pl-5 text-sm">
              {(Array.isArray(lk.steps) ? lk.steps : []).map((s, i) => (
                <li key={i}>{text(s)}</li>
              ))}
            </ol>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-muted">
        Оттенки ориентировочные: на экране цвет может отличаться, подбирайте вживую при дневном свете.
      </p>
    </Section>
  );
}

function CareFace({ shape }: { shape: string }) {
  const label = { fontSize: 9, fontWeight: 700, fill: INK };
  return (
    <svg viewBox="0 0 120 150" aria-hidden className="w-32 flex-none text-ink">
      <path d="M22 62 C22 28 40 12 60 12 C82 12 100 30 98 64 C90 46 78 38 60 36 C42 38 30 48 22 62 Z" fill="var(--color-care-hair)" stroke={INK} strokeWidth="2" />
      <path d={FACE[shape] ?? FACE.oval} fill="var(--color-care-skin)" stroke={INK} strokeWidth="2.5" />
      <path d="M24 58 C28 30 42 16 60 16 C80 16 94 32 96 58 C86 42 74 34 60 34 C46 34 34 42 24 58 Z" fill="var(--color-care-hair)" stroke={INK} strokeWidth="1.6" />
      <path d="M32 58 Q42 50 52 56" stroke="var(--color-care-brow)" strokeWidth="4.5" fill="none" strokeLinecap="round" />
      <path d="M68 56 Q78 50 88 58" stroke="var(--color-care-brow)" strokeWidth="4.5" fill="none" strokeLinecap="round" />
      <ellipse cx="43" cy="68" rx="7" ry="3.6" fill="var(--color-care-eye)" />
      <ellipse cx="77" cy="68" rx="7" ry="3.6" fill="var(--color-care-eye)" />
      <path d="M56 78 Q60 92 64 78" fill="none" stroke="var(--color-care-nose)" strokeWidth="1.6" />
      <path d="M50 108 Q60 114 70 108" fill="none" stroke="var(--color-care-lips)" strokeWidth="2.2" strokeLinecap="round" />
      <path d="M28 96 Q34 124 60 132 Q86 124 92 96" fill="var(--color-care-neck)" opacity=".45" />
      <text x="56" y="48" style={label}>1</text>
      <text x="24" y="92" style={label}>2</text>
      <text x="88" y="104" style={label}>3</text>
      <text x="57" y="126" style={label}>4</text>
    </svg>
  );
}

export function Care({ care, faceShape }: { care: unknown; faceShape: unknown }) {
  const data = obj(care);
  const steps = list(data.steps);
  if (steps.length === 0) return null;
  const face = obj(faceShape);
  return (
    <Section title="Уход за лицом">
      <div className="mt-3 grid gap-6 md:grid-cols-2">
        <div>
          <h3 className="font-display font-extrabold">Ваши шаги</h3>
          <ul>
            {steps.map((z) => (
              <li key={text(z.id)} className="border-b-2 border-dashed border-ink/20 py-2">
                <p className="font-semibold">{text(z.name)}</p>
                <p className="text-xs text-muted">{text(z.note)}</p>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="font-display font-extrabold">Зоны ухода</h3>
          <p className="mt-1 text-sm text-muted">
            Форма лица: {text(face.name).toLowerCase()}. {text(data.goal)}
          </p>
          <div className="mt-3 flex items-start gap-3">
            <CareFace shape={text(face.id)} />
            <ol className="space-y-1 text-sm">
              {list(data.placement).map((p, i) => (
                <li key={i}>
                  <b>{`${i + 1}. ${text(p.name)}:`}</b> {text(p.text)}
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
      <ul className="mt-5 grid gap-4 md:grid-cols-3">
        {list(data.routines).map((lk) => (
          <li key={text(lk.id)} className="min-w-0 break-inside-avoid rounded-media border-2 border-ink p-3">
            <p className="font-display font-extrabold">{text(lk.title)}</p>
            <ol className="mt-2 min-w-0 list-decimal space-y-1 break-words hyphens-auto pl-5 text-sm">
              {(Array.isArray(lk.steps) ? lk.steps : []).map((step, i) => (
                <li key={i}>{text(step)}</li>
              ))}
            </ol>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-muted">Рекомендации по уходу, не назначение врача.</p>
    </Section>
  );
}
