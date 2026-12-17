import type { Schemas } from "@/shared/api/contract";
import { api } from "@/shared/api/public-api";

export type FreePreview = Schemas["FreePreviewOut"];
export type FreePreviewResult = Schemas["FreePreviewResultOut"];

export const startFreePreview = (photoId: string) =>
  api("post", "/api/photos/{photo_id}/free-preview", {
    path: { photo_id: photoId },
  });

export const getFreePreview = (photoId: string) =>
  api("get", "/api/photos/{photo_id}/free-preview", {
    path: { photo_id: photoId },
    init: { cache: "no-store" },
  });

export function limitMessage(reason: string | null | undefined): string {
  switch (reason) {
    case "device_limit":
      return "Бесплатный мини-разбор уже был использован на этом устройстве. Вы можете сразу перейти к полному разбору.";
    case "face_duplicate":
      return "Для этого лица бесплатный мини-разбор уже делали. Полный разбор со всеми 8 образами доступен сразу ниже.";
    case "ip_rate_limit":
      return "Достигнут дневной лимит бесплатных проб с вашего адреса. Полный разбор доступен сразу ниже.";
    case "daily_budget":
      return "Дневной лимит бесплатных мини-разборов на сегодня исчерпан. Вы можете сразу оформить полный разбор.";
    case "disabled":
      return "Бесплатные мини-разборы сейчас на паузе. Полный разбор доступен сразу ниже.";
    default:
      return "Бесплатный мини-разбор сейчас недоступен. Вы можете сразу перейти к полному разбору.";
  }
}
