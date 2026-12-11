/**
 * Проверка лица прямо в браузере (MediaPipe, бесплатно, фото никуда не уходит).
 * Смотрим уже нормализованное сервером фото: так работают и HEIC с iPhone.
 * Если детектор не загрузился (старый браузер, сеть), не мешаем заказу — проверка мягкая.
 */
import type { FaceDetector } from "@mediapipe/tasks-vision";

export type FaceVerdict = "ok" | "none" | "many" | "small" | "blurry" | "unchecked";

export const FACE_MESSAGES: Record<Exclude<FaceVerdict, "ok" | "unchecked">, string> = {
  none: "На фото не видно лица. Выберите фото, где лицо смотрит в камеру и хорошо освещено.",
  many: "На фото несколько лиц. Нужно фото, где в кадре один человек.",
  small: "Лицо слишком мелкое. Выберите фото крупнее, где лицо занимает заметную часть кадра.",
  blurry: "Лицо на фото размыто. Выберите более чёткое фото.",
};

// Лицо уже этой доли короткой стороны кадра модели почти не разглядеть.
const MIN_FACE_SHARE = 0.15;
const MIN_SCORE = 0.6;
// Порог резкости (дисперсия лапласиана на лице 128×128). Мягкий: режем только явный смаз.
const MIN_SHARPNESS = 12;

let detector: Promise<FaceDetector | null> | null = null;

function loadDetector(): Promise<FaceDetector | null> {
  detector ??= import("@mediapipe/tasks-vision")
    .then(async ({ FaceDetector, FilesetResolver }) => {
      const files = await FilesetResolver.forVisionTasks("/face/wasm");
      return FaceDetector.createFromOptions(files, {
        baseOptions: { modelAssetPath: "/face/blaze_face_short_range.tflite" },
        runningMode: "IMAGE",
        minDetectionConfidence: MIN_SCORE,
      });
    })
    .catch(() => null);
  return detector;
}

/** Заранее подгружаем детектор, пока человек выбирает фото: проверка после загрузки не ждёт сеть. */
export function warmFaceDetector(): void {
  if (typeof window === "undefined") return;
  const start = () => void loadDetector();
  if ("requestIdleCallback" in window) window.requestIdleCallback(start, { timeout: 3000 });
  else setTimeout(start, 1500);
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = src;
  });
}

/** Резкость: дисперсия лапласиана по яркости (чем меньше, тем сильнее размыто). */
export function sharpness(gray: Float32Array, size: number): number {
  let sum = 0;
  let sq = 0;
  let n = 0;
  for (let y = 1; y < size - 1; y++)
    for (let x = 1; x < size - 1; x++) {
      const i = y * size + x;
      const v = 4 * gray[i]! - gray[i - 1]! - gray[i + 1]! - gray[i - size]! - gray[i + size]!;
      sum += v;
      sq += v * v;
      n++;
    }
  const mean = sum / n;
  return sq / n - mean * mean;
}

function faceSharpness(
  img: HTMLImageElement,
  box: { originX: number; originY: number; width: number; height: number },
): number | null {
  const size = 128;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return null;
  ctx.drawImage(img, box.originX, box.originY, box.width, box.height, 0, 0, size, size);
  const { data } = ctx.getImageData(0, 0, size, size);
  const gray = new Float32Array(size * size);
  for (let i = 0; i < gray.length; i++)
    gray[i] = 0.299 * data[i * 4]! + 0.587 * data[i * 4 + 1]! + 0.114 * data[i * 4 + 2]!;
  return sharpness(gray, size);
}

/** Решение по найденным рамкам лиц; отдельно от MediaPipe, чтобы проверять тестами. */
export function judgeFaces(
  boxes: { width: number; height: number }[],
  image: { width: number; height: number },
): FaceVerdict {
  if (boxes.length === 0) return "none";
  if (boxes.length > 1) return "many";
  const face = boxes[0]!;
  const side = Math.min(image.width, image.height);
  return Math.max(face.width, face.height) < side * MIN_FACE_SHARE ? "small" : "ok";
}

export async function checkFace(src: string): Promise<FaceVerdict> {
  try {
    const d = await loadDetector();
    if (!d) return "unchecked";
    const img = await loadImage(src);
    const found = d.detect(img).detections;
    const boxes = found.map(
      (f) => f.boundingBox ?? { originX: 0, originY: 0, width: 0, height: 0, angle: 0 },
    );
    const verdict = judgeFaces(boxes, { width: img.naturalWidth, height: img.naturalHeight });
    if (verdict !== "ok") return verdict;
    const sharp = faceSharpness(img, boxes[0]!);
    return sharp !== null && sharp < MIN_SHARPNESS ? "blurry" : "ok";
  } catch {
    return "unchecked";
  }
}
