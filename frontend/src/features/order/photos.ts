import { createClient } from "@/shared/api/client";
import type { Schemas } from "@/shared/api/contract";
export type FaceBox = Schemas["FaceOut"];
export type CropBox = Schemas["CropOut"];
export type UploadedPhoto = Schemas["PhotoOut"];

export const MAX_PHOTO_BYTES = 15 * 1024 * 1024;
export const ACCEPTED_TYPES = [
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/heic",
  "image/heif",
  "image/heic-sequence",
  "image/heif-sequence",
];

const MESSAGES = {
  photo_empty: "Файл пустой. Выберите другое фото.",
  photo_too_big: "Фото больше 15 МБ. Выберите файл поменьше.",
  photo_unsupported_format: "Подходят только JPG, PNG, WEBP и HEIC (фото с iPhone).",
  photo_broken: "Файл повреждён или не открывается. Попробуйте другое фото.",
  photo_too_many_pixels:
    "Слишком большое разрешение. Подойдёт фото до 40 мегапикселей.",
  photo_too_small: "Фото слишком маленькое: нужна сторона от 512 пикселей.",
  photo_bad_aspect:
    "Слишком вытянутое фото. Максимальное соотношение сторон — 3:1.",
  no_face: "Не нашли лицо на фото. Снимите так, чтобы лицо было целиком в кадре.",
  many_faces: "На фото больше одного лица. Нужен снимок, где вы одна.",
  face_small: "Лицо слишком маленькое. Подойдите ближе или обрежьте фото вокруг лица.",
  blur: "Фото размытое. Снимите при хорошем свете и держите телефон ровно.",
  too_dark: "На фото темно, цвета искажаются. Встаньте лицом к окну при дневном свете.",
  male_photo: "Такую фотку нельзя.",
  gender_unknown: "Не получилось разобрать фото. Загрузите другое: лицо крупно, при дневном свете.",
} as const satisfies Record<string, string>;

export function photoErrorMessage(code: string | undefined): string {
  return (
    (code && (MESSAGES as Record<string, string | undefined>)[code]) ||
    "Не получилось загрузить фото. Попробуйте ещё раз."
  );
}

/** Быстрая проверка в браузере. Окончательно файл всё равно проверяет сервер. */
export function precheck(file: File): string | null {
  if (file.size === 0) return MESSAGES.photo_empty;
  if (file.size > MAX_PHOTO_BYTES) return MESSAGES.photo_too_big;
  if (file.type && !ACCEPTED_TYPES.includes(file.type))
    return MESSAGES.photo_unsupported_format;
  return null;
}

const OFFLINE = "Нет связи с сервером. Проверьте интернет и попробуйте ещё раз.";

/** Контрактный клиент фото: свои тексты ошибок; 413 от прокси — «фото слишком большое». */
const photosApi = createClient({
  messages: MESSAGES,
  offline: OFFLINE,
  fallback: (status) => (status === 413 ? MESSAGES.photo_too_big : photoErrorMessage(undefined)),
});

const PROCESS_TIMEOUT_MS = 90_000;
const PROCESS_POLL_MS = 400;

async function wait(ms: number): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Загрузка: API выдаёт подписанную форму, браузер кладёт файл прямо в хранилище,
 * затем API только регистрирует загрузку, а воркер проверяет и сохраняет фото.
 * Браузер коротко опрашивает готовность.
 */
export async function uploadPhoto(
  file: File,
): Promise<
  { ok: true; photo: UploadedPhoto } | { ok: false; message: string }
> {
  const start = await photosApi("post", "/api/photos/uploads");
  if (!start.ok) return { ok: false, message: start.message };
  const form = start.data;

  const body = new FormData();
  for (const [k, v] of Object.entries(form.fields)) body.append(k, v);
  body.append("file", file);
  // Файл уходит прямо в хранилище (не API из контракта): если запрос оборвался,
  // связь с сайтом при этом может быть в порядке, поэтому не пишем «нет связи».
  const put = await fetch(form.url, { method: "POST", body }).catch(() => null);
  if (!put)
    return {
      ok: false,
      message:
        "Фото не загрузилось. Попробуйте ещё раз — если не выйдет, выберите другое фото.",
    };
  if (!put.ok)
    return {
      ok: false,
      // S3 отвечает 400, если файл больше лимита из подписанной формы.
      message: photoErrorMessage(
        put.status === 400 && file.size > MAX_PHOTO_BYTES ? "photo_too_big" : undefined,
      ),
    };

  const saved = await photosApi("post", "/api/photos", { body: { upload_id: form.upload_id } });
  if (!saved.ok) return { ok: false, message: saved.message };
  let photo = saved.data;
  const deadline = Date.now() + PROCESS_TIMEOUT_MS;
  while (photo.status === "processing") {
    if (Date.now() > deadline) {
      return {
        ok: false,
        message: "Фото всё ещё обрабатывается. Подождите немного и попробуйте ещё раз.",
      };
    }
    await wait(PROCESS_POLL_MS);
    const next = await photosApi("get", "/api/photos/{photo_id}", {
      path: { photo_id: photo.id },
    });
    if (!next.ok) return { ok: false, message: next.message };
    photo = next.data;
  }
  if (photo.status === "failed") {
    return { ok: false, message: photoErrorMessage(photo.reject_code ?? undefined) };
  }
  if (photo.status !== "checked" || photo.width == null || photo.height == null) {
    return { ok: false, message: photoErrorMessage(undefined) };
  }
  return { ok: true, photo };
}

export const photoFrameUrl = (id: string) =>
  `/api/photos/${encodeURIComponent(id)}/frame`;
