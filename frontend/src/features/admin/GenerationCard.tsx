"use client";
import { generationVideoUrl } from "@/features/admin/admin";
import { generationStatusLabel, orderStatusLabel } from "@/features/order/status";
import { money, moscowDateTime } from "@/shared/lib/format";
import { ResultMedia } from "@/shared/ui/ResultMedia";

/** Превью одной генерации: само видео или фото, без внутренних ID. */
export function GenerationPreview({
  orderId,
  kind,
  title,
  ready,
}: {
  orderId: string;
  kind: "video" | "photo" | string;
  title: string;
  ready: boolean;
}) {
  const mediaKind = kind === "photo" ? "photo" : "video";
  if (!ready) {
    return (
      <div className="flex aspect-portrait w-full items-center justify-center rounded-media bg-media px-3 text-center text-sm text-muted">
        Файла ещё нет
      </div>
    );
  }
  return (
    <ResultMedia
      kind={mediaKind}
      src={generationVideoUrl(orderId)}
      label={title}
      className="aspect-portrait w-full"
    />
  );
}

export function generationBuyerLabel(source?: string | null, email?: string | null) {
  return source === "admin" ? "Проверка из админки" : (email ?? "Почта не указана");
}

export function generationAmountLabel(source?: string | null, amountKopecks = 0) {
  return source === "admin" ? "без оплаты" : money(amountKopecks);
}

export function GenerationMeta({
  title,
  email,
  source,
  createdAt,
  amountKopecks,
  generationStatus,
  orderStatus,
}: {
  title: string;
  email?: string | null;
  source?: string | null;
  createdAt: string;
  amountKopecks: number;
  generationStatus?: string | null;
  orderStatus?: string | null;
}) {
  return (
    <div className="min-w-0">
      <p className="font-semibold">{title}</p>
      <p className="mt-1 truncate text-sm text-muted">{generationBuyerLabel(source, email)}</p>
      <p className="mt-1 text-sm text-muted">
        {moscowDateTime(createdAt)} · {generationAmountLabel(source, amountKopecks)}
      </p>
      <p className="mt-1 text-sm">
        {generationStatus ? generationStatusLabel(generationStatus) : "Генерации нет"}
        {orderStatus ? ` · ${orderStatusLabel(orderStatus)}` : ""}
      </p>
    </div>
  );
}
