export type StoryPaletteColor = {
  name: string;
  hex: string;
};

export type StoryCardInput = {
  images: string[];
  faceShapeName: string;
  colorTypeName: string;
  palette: StoryPaletteColor[];
  lookTitle?: string;
  badge?: string;
};

const WIDTH = 1080;
const HEIGHT = 1920;

type ThemeTokens = {
  paper: string;
  ink: string;
  muted: string;
  card: string;
  yellow: string;
  pinkSoft: string;
  lilac: string;
  pop: string;
  font: string;
};

function cssToken(name: string, fallback: string): string {
  if (typeof window === "undefined" || !document.documentElement) return fallback;
  const val = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return val || fallback;
}

function readTheme(): ThemeTokens {
  return {
    paper: cssToken("--color-paper", "rgb(255 246 238)"),
    ink: cssToken("--color-ink", "rgb(26 10 20)"),
    muted: cssToken("--color-muted", "rgb(92 61 74)"),
    card: cssToken("--color-card", "rgb(255 255 255)"),
    yellow: cssToken("--color-yellow", "rgb(255 229 102)"),
    pinkSoft: cssToken("--color-pink-soft", "rgb(255 208 230)"),
    lilac: cssToken("--color-lilac", "rgb(201 184 255)"),
    pop: cssToken("--color-accent", "rgb(255 61 127)"),
    font: '"Montserrat Variable", "Montserrat", system-ui, -apple-system, sans-serif',
  };
}

function roundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.arcTo(x + w, y, x + w, y + h, radius);
  ctx.arcTo(x + w, y + h, x, y + h, radius);
  ctx.arcTo(x, y + h, x, y, radius);
  ctx.arcTo(x, y, x + w, y, radius);
  ctx.closePath();
}

function drawPopBox(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
  fill: string,
  ink: string,
  border = 6,
  shadow = 10,
) {
  ctx.save();
  roundedRect(ctx, x + shadow, y + shadow, w, h, r);
  ctx.fillStyle = ink;
  ctx.fill();

  roundedRect(ctx, x, y, w, h, r);
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.lineWidth = border;
  ctx.strokeStyle = ink;
  ctx.stroke();
  ctx.restore();
}

function drawImageCover(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
  focusY = 0.25,
) {
  const iw = img.naturalWidth || img.width;
  const ih = img.naturalHeight || img.height;
  if (!iw || !ih) return;

  const targetRatio = w / h;
  const imgRatio = iw / ih;
  let sx = 0;
  let sy = 0;
  let sw = iw;
  let sh = ih;

  if (imgRatio > targetRatio) {
    sw = ih * targetRatio;
    sx = (iw - sw) / 2;
  } else {
    sh = iw / targetRatio;
    sy = Math.max(0, (ih - sh) * focusY);
  }

  ctx.save();
  roundedRect(ctx, x, y, w, h, r);
  ctx.clip();
  ctx.drawImage(img, sx, sy, sw, sh, x, y, w, h);
  ctx.restore();
}

function wrapText(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
  maxLines = 2,
): string[] {
  const words = text.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return [];
  const lines: string[] = [];
  let current = words[0] ?? "";

  for (let i = 1; i < words.length; i++) {
    const word = words[i] ?? "";
    const candidate = `${current} ${word}`;
    if (ctx.measureText(candidate).width <= maxWidth) {
      current = candidate;
    } else {
      lines.push(current);
      current = word;
      if (lines.length === maxLines - 1) {
        const rest = [current, ...words.slice(i + 1)].join(" ");
        lines.push(rest);
        return lines;
      }
    }
  }
  lines.push(current);
  return lines.slice(0, maxLines);
}

/**
 * Загружает картинку через fetch + objectURL, чтобы canvas никогда не ловил SecurityError.
 */
async function loadSafeImage(url: string): Promise<HTMLImageElement> {
  const res = await fetch(url, { credentials: "include" });
  if (!res.ok) throw new Error(`Не удалось загрузить фото (${res.status})`);
  const blob = await res.blob();
  const objectUrl = URL.createObjectURL(blob);
  try {
    return await new Promise<HTMLImageElement>((resolve, reject) => {
      const img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("Не удалось декодировать фото"));
      img.src = objectUrl;
    });
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

/**
 * Генерирует вертикальную карточку 1080×1920 (9:16) для сторис прямо в браузере.
 */
export async function renderStoryCard(input: StoryCardInput): Promise<Blob> {
  if (typeof document === "undefined") {
    throw new Error("Генерация сторис доступна только в браузере");
  }
  if (document.fonts?.ready) {
    await document.fonts.ready.catch(() => undefined);
  }

  const urls = input.images.filter(Boolean).slice(0, 4);
  const loaded = (
    await Promise.all(urls.map((u) => loadSafeImage(u).catch(() => null)))
  ).filter((img): img is HTMLImageElement => img !== null);

  if (loaded.length === 0) {
    throw new Error("Не удалось загрузить фото образа для карточки");
  }

  const theme = readTheme();
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas 2D недоступен");

  // 1. Тёплый фирменный фон с мягкими пятнами (как в globals.css)
  ctx.fillStyle = theme.paper;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  const glows: [number, number, number, string][] = [
    [120, 140, 620, theme.pinkSoft],
    [980, 220, 560, theme.yellow],
    [920, 1720, 600, theme.lilac],
  ];
  for (const [gx, gy, gr, color] of glows) {
    ctx.save();
    ctx.globalAlpha = 0.55;
    const g = ctx.createRadialGradient(gx, gy, 0, gx, gy, gr);
    g.addColorStop(0, color);
    g.addColorStop(1, "rgba(255 246 238 / 0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, WIDTH, HEIGHT);
    ctx.restore();
  }

  const pad = 76;
  const innerW = WIDTH - pad * 2;

  // 2. Шапка: бренд + подзаголовок
  ctx.font = `800 32px ${theme.font}`;
  const brandText = "MYFACE STYLE";
  const brandW = ctx.measureText(brandText).width + 64;
  drawPopBox(ctx, pad, 76, brandW, 68, 34, theme.yellow, theme.ink, 5, 6);
  ctx.fillStyle = theme.ink;
  ctx.textBaseline = "middle";
  ctx.fillText(brandText, pad + 32, 76 + 35);

  ctx.font = `800 26px ${theme.font}`;
  ctx.fillStyle = theme.muted;
  ctx.textAlign = "right";
  ctx.fillText("РАЗБОР ЛИЦА И СТИЛЯ", WIDTH - pad, 76 + 35);
  ctx.textAlign = "left";

  // 3. Главный блок с фото (1 крупный портрет или коллаж 2×2)
  const photoTop = 186;
  const photoH = input.palette.length > 0 ? 1050 : 1140;
  drawPopBox(ctx, pad, photoTop, innerW, photoH, 36, theme.card, theme.ink, 6, 12);

  const frameInset = 18;
  const fx = pad + frameInset;
  const fy = photoTop + frameInset;
  const fw = innerW - frameInset * 2;
  const fh = photoH - frameInset * 2;

  if (loaded.length >= 4) {
    const gap = 16;
    const cw = (fw - gap) / 2;
    const ch = (fh - gap) / 2;
    const positions: [number, number][] = [
      [fx, fy],
      [fx + cw + gap, fy],
      [fx, fy + ch + gap],
      [fx + cw + gap, fy + ch + gap],
    ];
    positions.forEach(([px, py], i) => {
      const img = loaded[i];
      if (!img) return;
      drawImageCover(ctx, img, px, py, cw, ch, 22, 0.2);
      roundedRect(ctx, px, py, cw, ch, 22);
      ctx.lineWidth = 4;
      ctx.strokeStyle = theme.ink;
      ctx.stroke();
    });
  } else if (loaded.length >= 2) {
    const gap = 16;
    const cw = (fw - gap) / 2;
    for (let i = 0; i < 2; i++) {
      const img = loaded[i];
      if (!img) continue;
      const px = fx + i * (cw + gap);
      drawImageCover(ctx, img, px, fy, cw, fh, 24, 0.22);
      roundedRect(ctx, px, fy, cw, fh, 24);
      ctx.lineWidth = 4;
      ctx.strokeStyle = theme.ink;
      ctx.stroke();
    }
  } else {
    const first = loaded[0];
    if (first) {
      drawImageCover(ctx, first, fx, fy, fw, fh, 24, 0.22);
      roundedRect(ctx, fx, fy, fw, fh, 24);
      ctx.lineWidth = 4;
      ctx.strokeStyle = theme.ink;
      ctx.stroke();
    }
  }

  // Бейдж на фото (название образа или подпись)
  const badgeLabel = input.badge || input.lookTitle;
  if (badgeLabel) {
    ctx.font = `800 26px ${theme.font}`;
    const clipped = badgeLabel.length > 34 ? `${badgeLabel.slice(0, 33)}…` : badgeLabel;
    const bw = Math.min(fw - 40, ctx.measureText(clipped).width + 48);
    drawPopBox(ctx, fx + 20, fy + 20, bw, 56, 28, theme.card, theme.ink, 4, 5);
    ctx.fillStyle = theme.ink;
    ctx.textBaseline = "middle";
    ctx.fillText(clipped, fx + 44, fy + 49, bw - 48);
  }

  // 4. Две карточки: Форма лица и Цветотип
  const cardsTop = photoTop + photoH + 38;
  const cardGap = 24;
  const halfW = (innerW - cardGap) / 2;
  const cardH = 216;

  const drawStatCard = (
    x: number,
    bg: string,
    eyebrow: string,
    value: string,
  ) => {
    drawPopBox(ctx, x, cardsTop, halfW, cardH, 28, bg, theme.ink, 5, 8);
    ctx.fillStyle = theme.muted;
    ctx.textBaseline = "top";
    ctx.font = `800 22px ${theme.font}`;
    ctx.fillText(eyebrow, x + 28, cardsTop + 26);

    const fontSize = value.length > 16 ? 34 : 42;
    ctx.font = `900 ${fontSize}px ${theme.font}`;
    ctx.fillStyle = theme.ink;
    const lines = wrapText(ctx, value || "—", halfW - 56, 2);
    lines.forEach((line, idx) => {
      ctx.fillText(line, x + 28, cardsTop + 72 + idx * (fontSize + 8), halfW - 56);
    });
  };

  drawStatCard(pad, theme.yellow, "ФОРМА ЛИЦА", input.faceShapeName);
  drawStatCard(pad + halfW + cardGap, theme.pinkSoft, "ЦВЕТОТИП", input.colorTypeName);

  // 5. Палитра одежды (до 8 кружков)
  const swatches = input.palette.filter((c) => Boolean(c.hex)).slice(0, 8);
  const paletteTop = cardsTop + cardH + 34;
  if (swatches.length > 0) {
    const palH = 166;
    drawPopBox(ctx, pad, paletteTop, innerW, palH, 28, theme.card, theme.ink, 5, 8);
    ctx.fillStyle = theme.muted;
    ctx.textBaseline = "top";
    ctx.font = `800 22px ${theme.font}`;
    ctx.fillText("МОЯ ПАЛИТРА", pad + 30, paletteTop + 24);

    const count = swatches.length;
    const radius = 36;
    const rowW = innerW - 60;
    const step = count > 1 ? Math.min(106, (rowW - radius * 2) / (count - 1)) : 0;
    const totalRowW = radius * 2 + step * (count - 1);
    const startX = pad + (innerW - totalRowW) / 2 + radius;
    const cy = paletteTop + 108;

    swatches.forEach((c, i) => {
      const cx = startX + i * step;
      ctx.beginPath();
      ctx.arc(cx, cy, radius, 0, Math.PI * 2);
      ctx.fillStyle = c.hex;
      ctx.fill();
      ctx.lineWidth = 4;
      ctx.strokeStyle = theme.ink;
      ctx.stroke();
    });
  }

  // 6. Нижний бейдж myfacestyle.ru
  const footerY = HEIGHT - 122;
  ctx.font = `900 34px ${theme.font}`;
  const siteText = "myfacestyle.ru";
  const siteW = ctx.measureText(siteText).width + 72;
  const siteX = (WIDTH - siteW) / 2;
  drawPopBox(ctx, siteX, footerY, siteW, 68, 34, theme.ink, theme.ink, 4, 0);
  ctx.fillStyle = theme.paper;
  ctx.textBaseline = "middle";
  ctx.textAlign = "center";
  ctx.fillText(siteText, WIDTH / 2, footerY + 35);
  ctx.textAlign = "left";

  return await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) resolve(blob);
        else reject(new Error("Не удалось сохранить карточку"));
      },
      "image/png",
      0.95,
    );
  });
}
