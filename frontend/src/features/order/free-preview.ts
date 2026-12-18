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

const LIMIT_ENDED =
  "Лимит бесплатного мини-разбора закончился. Вы можете сразу открыть полный разбор на 8 образов и PDF на A4.";

export function limitMessage(reason: string | null | undefined): string {
  switch (reason) {
    case "device_limit":
    case "face_duplicate":
    case "ip_rate_limit":
      return LIMIT_ENDED;
    case "daily_budget":
      return "Дневной лимит бесплатного мини-разбора закончился. Вы можете сразу открыть полный разбор на 8 образов и PDF на A4.";
    case "disabled":
      return "Бесплатные мини-разборы сейчас на паузе. Вы можете сразу открыть полный разбор на 8 образов и PDF на A4.";
    default:
      return "Бесплатный мини-разбор сейчас недоступен. Вы можете сразу открыть полный разбор на 8 образов и PDF на A4.";
  }
}
