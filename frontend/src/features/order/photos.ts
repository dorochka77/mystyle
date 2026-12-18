import { createClient } from "@/shared/api/client";
import type { Schemas } from "@/shared/api/contract";
export type FaceBox = Schemas["FaceOut"];
export type CropBox = Schemas["CropOut"];
export type UploadedPhoto = Schemas["PhotoOut"];

export const MAX_PHOTO_BYTES = 15 * 1024 * 1024;
export const CHUNK_SIZE_BYTES = 256 * 1024;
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

async function wait(ms: number, signal?: AbortSignal): Promise<void> {
  if (ms <= 0 || signal?.aborted) return;
  await new Promise<void>((resolve) => {
    const onAbort = () => {
      clearTimeout(timer);
      resolve();
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

type Result<T> = { ok: true; data: T } | { ok: false; message: string; code?: string; status?: number };

/** Обрыв связи, таймаут прокси или перегрузка: такой запрос стоит повторить. 4xx с кодом окончательны. */
export function isTransient(r: { ok: boolean; status?: number }): boolean {
  if (r.ok) return false;
  return r.status === undefined || r.status === 0 || r.status === 429 || r.status >= 500;
}

/** Паузы перед повторами коротких запросов API: две попытки сверх первой. */
const API_RETRY_MS = [800, 2_000] as const;

/** Короткий запрос к API с повторами при обрыве. На телефоне связь моргает, и одна неудача ломала загрузку. */
export async function withRetry<T>(
  call: () => Promise<Result<T>>,
  delays: readonly number[] = API_RETRY_MS,
  signal?: AbortSignal,
): Promise<Result<T>> {
  let last = await call();
  for (const d of delays) {
    if (signal?.aborted || !isTransient(last)) return last;
    await wait(d, signal);
    if (signal?.aborted) return last;
    last = await call();
  }
  return last;
}

/** Тексты, когда файл так и не дошёл до нас. */
export const UPLOAD_FAILED =
  "Фото не загрузилось: связь оборвалась. Проверьте интернет (лучше Wi‑Fi) и попробуйте ещё раз.";
export const READ_FAILED =
  "Не получилось открыть фото на телефоне. Выберите его ещё раз или сохраните в галерею и загрузите оттуда.";

async function readBytes(file: File): Promise<ArrayBuffer> {
  if (typeof file.arrayBuffer === "function") return file.arrayBuffer();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as ArrayBuffer);
    reader.onerror = () => reject(reader.error);
    reader.readAsArrayBuffer(file);
  });
}

/**
 * Копия выбранных файлов в памяти. Делать сразу после выбора, до сброса input.value:
 * Safari на iPhone иногда теряет доступ к файлу из галереи, и позже его уже не прочитать.
 */
export async function readPicked(
  files: File[],
): Promise<{ ok: true; files: File[] } | { ok: false; message: string }> {
  try {
    const copies = await Promise.all(
      files.map(async (f) => new File([await readBytes(f)], f.name, { type: f.type, lastModified: f.lastModified })),
    );
    if (copies.some((c, i) => c.size === 0 && files[i]!.size > 0)) return { ok: false, message: READ_FAILED };
    return { ok: true, files: copies };
  } catch {
    return { ok: false, message: READ_FAILED };
  }
}

export type UploadOptions = {
  /** Паузы перед повторами отправки в хранилище: две попытки сверх первой. */
  retryDelaysMs?: readonly number[];
  /** Сколько ждать одну отправку в хранилище, прежде чем считать её оборванной. */
  attemptTimeoutMs?: number;
  /** Паузы перед повторами коротких запросов API (старт, регистрация). */
  apiRetryMs?: readonly number[];
  /** Размер одного фрагмента для докачки при падении прямой загрузки. */
  chunkSizeBytes?: number;
  /** Паузы перед повторами одного фрагмента при обрыве. */
  chunkRetryDelaysMs?: readonly number[];
  /** Таймаут отправки одного фрагмента. */
  chunkTimeoutMs?: number;
  /** Внешний сигнал отмены текущей загрузки. */
  signal?: AbortSignal;
};
const RETRY_DELAYS_MS = [1_500, 3_000] as const;
const ATTEMPT_TIMEOUT_MS = 60_000;
const CHUNK_RETRY_DELAYS_MS = [800, 1_500, 3_000] as const;
const CHUNK_TIMEOUT_MS = 25_000;

type PutResult = { ok: true } | { ok: false; reason: string; tooBig?: boolean };

function linkAbort(parent: AbortSignal | undefined, child: AbortController): () => void {
  if (!parent) return () => {};
  if (parent.aborted) {
    child.abort();
    return () => {};
  }
  const onAbort = () => child.abort();
  parent.addEventListener("abort", onAbort, { once: true });
  return () => parent.removeEventListener("abort", onAbort);
}

async function putOnce(
  url: string,
  body: FormData,
  timeoutMs: number,
  controller: AbortController,
  externalSignal?: AbortSignal,
): Promise<PutResult> {
  const unlink = linkAbort(externalSignal, controller);
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  try {
    const res = await fetch(url, { method: "POST", body, signal: controller.signal });
    if (res.ok) return { ok: true };
    return { ok: false, reason: `s3_status_${res.status}` };
  } catch {
    return { ok: false, reason: timedOut ? "s3_timeout" : "s3_network" };
  } finally {
    clearTimeout(timer);
    unlink();
  }
}

/** Файл прямо в хранилище; при обрыве повторяем строго последовательно с отменой предыдущей попытки. */
async function putToStorage(
  form: { url: string; fields: Record<string, string> },
  file: File,
  opts: UploadOptions,
): Promise<PutResult> {
  const delays = opts.retryDelaysMs ?? RETRY_DELAYS_MS;
  let last: PutResult = { ok: false, reason: "s3_network" };
  for (let attempt = 0; attempt <= delays.length; attempt++) {
    if (opts.signal?.aborted) return { ok: false, reason: "aborted" };
    if (attempt > 0) await wait(delays[attempt - 1]!, opts.signal);
    if (opts.signal?.aborted) return { ok: false, reason: "aborted" };
    const controller = new AbortController();
    const body = new FormData();
    for (const [k, v] of Object.entries(form.fields)) body.append(k, v);
    body.append("file", file);
    try {
      last = await putOnce(form.url, body, opts.attemptTimeoutMs ?? ATTEMPT_TIMEOUT_MS, controller, opts.signal);
    } finally {
      controller.abort();
    }
    if (last.ok) return last;
    // S3 отвечает 400, если файл больше лимита из подписанной формы: повтор не поможет.
    if (last.reason === "s3_status_400" && file.size > MAX_PHOTO_BYTES) return { ...last, tooBig: true };
  }
  return last;
}

/** Докачка файла по частям (по 256 КБ) строго последовательно, с повтором только упавшего фрагмента. */
async function uploadChunked(
  uploadId: string,
  file: File,
  reason: string,
  opts: UploadOptions,
): Promise<{ ok: true } | { ok: false; message: string }> {
  const chunkSize = opts.chunkSizeBytes ?? CHUNK_SIZE_BYTES;
  const chunkDelays = opts.chunkRetryDelaysMs ?? CHUNK_RETRY_DELAYS_MS;
  const chunkTimeout = opts.chunkTimeoutMs ?? CHUNK_TIMEOUT_MS;
  const totalChunks = Math.max(1, Math.ceil(file.size / chunkSize));
  const uploaded = new Set<number>();

  for (let chunkIndex = 0; chunkIndex < totalChunks; chunkIndex++) {
    if (uploaded.has(chunkIndex)) continue;
    const start = chunkIndex * chunkSize;
    const end = Math.min(file.size, start + chunkSize);
    const slice = file.slice(start, end);

    let lastChunkRes: Result<Schemas["UploadChunkOut"]> = { ok: false, message: UPLOAD_FAILED };
    for (let attempt = 0; attempt <= chunkDelays.length; attempt++) {
      if (opts.signal?.aborted) return { ok: false, message: UPLOAD_FAILED };
      if (attempt > 0) await wait(chunkDelays[attempt - 1]!, opts.signal);
      if (opts.signal?.aborted) return { ok: false, message: UPLOAD_FAILED };
      const controller = new AbortController();
      const unlink = linkAbort(opts.signal, controller);
      const timer = setTimeout(() => controller.abort(), chunkTimeout);
      const body = new FormData();
      body.append("file", slice, file.name || "chunk.bin");
      body.append("total_chunks", String(totalChunks));
      try {
        lastChunkRes = await photosApi("post", "/api/photos/uploads/{upload_id}/chunks/{chunk_index}", {
          path: { upload_id: uploadId, chunk_index: chunkIndex },
          init: { body, signal: controller.signal },
        });
      } finally {
        clearTimeout(timer);
        unlink();
        controller.abort();
      }
      if (lastChunkRes.ok) break;
      if (!isTransient(lastChunkRes)) {
        const known = lastChunkRes.code && lastChunkRes.code in MESSAGES;
        return {
          ok: false,
          message: known || lastChunkRes.status === 413 ? lastChunkRes.message : UPLOAD_FAILED,
        };
      }
    }
    if (!lastChunkRes.ok) return { ok: false, message: UPLOAD_FAILED };
    uploaded.add(chunkIndex);
  }

  const completed = await withRetry(
    () =>
      photosApi("post", "/api/photos/uploads/{upload_id}/chunks/complete", {
        path: { upload_id: uploadId },
        body: { total_chunks: totalChunks, content_type: file.type || null, reason },
        init: opts.signal ? { signal: opts.signal } : undefined,
      }),
    opts.apiRetryMs,
    opts.signal,
  );
  if (!completed.ok) {
    const known = completed.code && completed.code in MESSAGES;
    return {
      ok: false,
      message: known || completed.status === 413 ? completed.message : UPLOAD_FAILED,
    };
  }
  return { ok: true };
}

/**
 * Загрузка: API выдаёт подписанную форму, браузер кладёт файл прямо в хранилище
 * (с повторами), а если хранилище недоступно, шлёт тот же файл через API
 * (крупные файлы — фрагментами по 256 КБ с повтором каждого фрагмента).
 * Затем API регистрирует загрузку, воркер проверяет фото, браузер коротко опрашивает готовность.
 */
export async function uploadPhoto(
  file: File,
  opts: UploadOptions = {},
): Promise<
  { ok: true; photo: UploadedPhoto } | { ok: false; message: string }
> {
  const start = await withRetry(
    () => photosApi("post", "/api/photos/uploads", opts.signal ? { init: { signal: opts.signal } } : undefined),
    opts.apiRetryMs,
    opts.signal,
  );
  if (!start.ok) return { ok: false, message: start.message };
  const form = start.data;

  const put = await putToStorage(form, file, opts);
  if (!put.ok) {
    if (put.tooBig) return { ok: false, message: MESSAGES.photo_too_big };
    const chunkSize = opts.chunkSizeBytes ?? CHUNK_SIZE_BYTES;
    if (file.size > chunkSize) {
      const chunked = await uploadChunked(form.upload_id, file, put.reason, opts);
      if (!chunked.ok) return chunked;
    } else {
      const controller = new AbortController();
      const unlink = linkAbort(opts.signal, controller);
      const timer = setTimeout(() => controller.abort(), opts.attemptTimeoutMs ?? ATTEMPT_TIMEOUT_MS);
      const body = new FormData();
      body.append("file", file);
      body.append("reason", put.reason);
      let viaApi: Result<Schemas["UploadFileOut"]>;
      try {
        viaApi = await photosApi("post", "/api/photos/uploads/{upload_id}/file", {
          path: { upload_id: form.upload_id },
          init: { body, signal: controller.signal },
        });
      } finally {
        clearTimeout(timer);
        unlink();
      }
      if (!viaApi.ok) {
        const known = viaApi.code && viaApi.code in MESSAGES;
        return { ok: false, message: known || viaApi.status === 413 ? viaApi.message : UPLOAD_FAILED };
      }
    }
  }

  // Повтор безопасен: тот же upload_id API регистрирует один раз и возвращает ту же запись.
  const saved = await withRetry(
    () =>
      photosApi("post", "/api/photos", {
        body: { upload_id: form.upload_id },
        init: opts.signal ? { signal: opts.signal } : undefined,
      }),
    opts.apiRetryMs,
    opts.signal,
  );
  if (!saved.ok) return { ok: false, message: saved.message };
  let photo = saved.data;
  const deadline = Date.now() + PROCESS_TIMEOUT_MS;
  while (photo.status === "processing") {
    if (opts.signal?.aborted) {
      return { ok: false, message: UPLOAD_FAILED };
    }
    if (Date.now() > deadline) {
      return {
        ok: false,
        message: "Фото всё ещё обрабатывается. Подождите немного и попробуйте ещё раз.",
      };
    }
    await wait(PROCESS_POLL_MS, opts.signal);
    const next = await photosApi("get", "/api/photos/{photo_id}", {
      path: { photo_id: photo.id },
      init: opts.signal ? { signal: opts.signal } : undefined,
    });
    // Обрыв во время опроса не ошибка загрузки: файл уже у нас, спросим ещё раз до общего срока.
    if (!next.ok) {
      if (isTransient(next)) continue;
      return { ok: false, message: next.message };
    }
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
