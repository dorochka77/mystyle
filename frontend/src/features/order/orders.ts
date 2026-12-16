
import type { Schemas } from "@/shared/api/contract";

export type OrderPayment = Schemas["PaymentOut"];
export type Order = Schemas["OrderOut"];
export type SharedVideo = Schemas["SharedVideoOut"];

/** Готовый ролик: отдаётся только владельцу заказа. */
export const orderVideoUrl = (id: string, download = false) =>
  `/api/orders/${encodeURIComponent(id)}/video${download ? "?download=true" : ""}`;

import { api } from "@/shared/api/public-api";

export const createOrder = (
  body: Omit<Schemas["OrderIn"], "privacy" | "pd_consent"> &
    Partial<Pick<Schemas["OrderIn"], "privacy" | "pd_consent">>,
) => api("post", "/api/orders", { body: body as Schemas["OrderIn"] });

/** Повтор относится к уже сохранённой покупке, а не к текущей версии шаблона. */
export const resumePayment = (id: string) =>
  api("post", "/api/orders/{order_id}/payment", { path: { order_id: id } });

export type OrderListItem = Schemas["OrderListItem"];

export const listOrders = (limit: number, offset: number) =>
  api("get", "/api/orders", { query: { limit, offset }, init: { cache: "no-store" } });

export const getOrder = (id: string) =>
  api("get", "/api/orders/{order_id}", {
    path: { order_id: id },
    init: { cache: "no-store" },
  });

/** Переход на другую страницу. Вынесен отдельно, чтобы в тестах его можно было подменить. */
export const nav = {
  go(url: string) {
    window.location.assign(url);
  },
};

/** Разрешаем переходить только по своим путям или на страницу платёжки по https. */
export function safeRedirect(url: string | null | undefined): string | null {
  if (!url) return null;
  if (url.startsWith("/") && !url.startsWith("//")) return url;
  try {
    return new URL(url).protocol === "https:" ? url : null;
  } catch {
    return null;
  }
}

/** «Закрыть доступ по ссылке»: прежняя ссылка перестаёт открываться, видео остаётся у владельца. */

export const checkPromo = (code: string) =>
  api("post", "/api/promo/check", { body: { code } });
