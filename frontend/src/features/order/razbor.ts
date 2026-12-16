import type { Schemas } from "@/shared/api/contract";
import { api } from "@/shared/api/public-api";

export type Razbor = Schemas["RazborOut"];

export const getRazbor = (id: string) =>
  api("get", "/api/orders/{order_id}/razbor", {
    path: { order_id: id },
    init: { cache: "no-store" },
  });

/** Картинка разбора: отдаётся только владельцу заказа. Версия меняется после перерисовки. */
export const razborImageUrl = (id: string, variant: string, version?: string) =>
  `/api/orders/${encodeURIComponent(id)}/razbor/images/${encodeURIComponent(variant)}${
    version ? `?v=${encodeURIComponent(version)}` : ""
  }`;

/** Бесплатных перерисовок на заказ; столько же считает сервер. */
export const REGEN_FREE = 3;

/** «Перегенерировать образ»: новый образ на месте старого: другая стрижка и оттенок. */
export const regenerateImage = (id: string, variant: string) =>
  api("post", "/api/orders/{order_id}/razbor/images/{variant}/regenerate", {
    path: { order_id: id, variant },
  });

/** Отпечаток картинок разбора: меняется после перерисовки и после готового набора оттенков. */
export const pdfVersion = (versions: Record<string, string>) => {
  const line = Object.keys(versions)
    .sort()
    .map((k) => `${k}:${versions[k]}`)
    .join("|");
  let h = 5381;
  for (let i = 0; i < line.length; i++) h = ((h * 33) ^ line.charCodeAt(i)) >>> 0;
  return h.toString(36);
};

/** Готовый PDF на A4, собранный на сервере. Версия в адресе не даёт браузеру отдать старый файл. */
export const razborPdfUrl = (id: string, version?: string) =>
  `/api/orders/${encodeURIComponent(id)}/razbor/pdf${version ? `?v=${encodeURIComponent(version)}` : ""}`;

export const STEPS = [
  { id: "check", title: "Проверяем фото", note: "Лицо и размер снимка" },
  { id: "analysis", title: "Определяем цветотип и форму лица", note: "По точкам лица и цвету кожи" },
  { id: "draw", title: "Рисуем стрижки и оттенки на вашем лице", note: "" },
  { id: "done", title: "Собираем разбор", note: "" },
] as const;

export type StepId = (typeof STEPS)[number]["id"];

/** Что сказать клиентке, если фото не подошло. Причины приходят с сервера. */
export const RETAKE_TEXTS: Record<string, string> = {
  no_face: "Не нашли лицо на фото. Снимите так, чтобы лицо было целиком в кадре.",
  many_faces: "На фото больше одного лица. Нужен снимок, где вы одна.",
  face_small: "Лицо слишком маленькое. Подойдите ближе или обрежьте фото вокруг лица.",
  blur: "Фото размытое. Снимите при хорошем свете и держите телефон ровно.",
  too_dark: "На фото темно, цвета искажаются. Встаньте лицом к окну при дневном свете.",
  colored_light: "Свет на фото цветной, из-за этого цвета неверные. Снимите при дневном свете.",
  male_photo: "Такую фотку нельзя.",
  gender_unknown: "Не получилось разобрать фото. Загрузите другое: лицо крупно, при дневном свете.",
};

export const retakeText = (reason: string) =>
  RETAKE_TEXTS[reason] ?? "Это фото не подошло для разбора. Попробуйте снять другое: лицо крупно и целиком в кадре.";

const STEP_IDS: string[] = STEPS.map((s) => s.id);

/** Ответ считаем разбором только если в нём есть известный шаг: так заказ другого вида не спутаем. */
export const isRazbor = (r: unknown): r is Razbor =>
  typeof r === "object" &&
  r !== null &&
  typeof (r as { step?: unknown }).step === "string" &&
  STEP_IDS.includes((r as { step: string }).step) &&
  Array.isArray((r as { image_variants?: unknown }).image_variants);

export type ColorSet = Razbor["color_sets"][number];

/** «Образ в других цветах»: отдельный заказ на 99 ₽, в ответе ссылка на оплату. */
export const buyColors = (id: string, look: string) =>
  api("post", "/api/orders/{order_id}/razbor/colors", {
    path: { order_id: id },
    body: { look },
  });

/**
 * Набор рисуется: страница опрашивает сервер. Неоплаченный набор не опрашиваем, брошенная
 * оплата висела бы вечно; после возврата с оплаты страница грузится заново.
 */
export const colorsPending = (sets: readonly ColorSet[] | undefined) =>
  (sets ?? []).some((s) => s.status === "queued" || s.status === "running");
