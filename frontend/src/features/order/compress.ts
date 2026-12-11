// Сжатие фото в браузере перед загрузкой: телефонное фото 3-8 МБ грузится
// по мобильной сети долго, а разбору хватает 2048 px по длинной стороне.
// Не меньше 2048: проверка лица на сервере требует лицо шире 200 px.
// Если браузер не умеет декодировать файл (HEIC не в Safari), шлём оригинал.

export const MAX_SIDE = 2048;
export const TARGET_BYTES = 600 * 1024;
const SKIP_BYTES = 700 * 1024;
const QUALITIES = [0.85, 0.75] as const;

export function targetSize(w: number, h: number, max = MAX_SIDE): { w: number; h: number } {
  const k = Math.min(1, max / Math.max(w, h));
  return { w: Math.round(w * k), h: Math.round(h * k) };
}

function jpegName(name: string): string {
  return `${name.replace(/\.[^.]+$/, "") || "photo"}.jpg`;
}

export async function compressPhoto(file: File): Promise<File> {
  if (file.type === "image/jpeg" && file.size <= SKIP_BYTES) return file;
  if (typeof createImageBitmap !== "function") return file;
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const { w, h } = targetSize(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (!ctx) return file;
    ctx.drawImage(bitmap, 0, 0, w, h);
    bitmap.close();
    let best: Blob | null = null;
    for (const q of QUALITIES) {
      best = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", q));
      if (!best || best.size <= TARGET_BYTES) break;
    }
    if (!best || best.size >= file.size) return file;
    return new File([best], jpegName(file.name), { type: "image/jpeg" });
  } catch {
    return file;
  }
}
