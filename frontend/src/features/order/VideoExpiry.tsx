import { moscowDateTime } from "@/shared/lib/format";

/** Одинаковый срок скачивания в заказе и на странице получателя. */
export function VideoExpiry({ expiresAt }: { expiresAt?: string | null }) {
  if (!expiresAt) return null;
  return (
    <p className="mt-3 text-sm text-muted">
      Скачать можно до {moscowDateTime(expiresAt)}.
    </p>
  );
}
