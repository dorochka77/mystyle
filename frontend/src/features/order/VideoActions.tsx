"use client";
import { useState } from "react";
import { orderVideoUrl } from "@/features/order/orders";
import { shareLink } from "@/features/share/share";
import { cx, outlineButton, primaryButton } from "@/shared/ui/styles";

/**
 * Действия с готовым видео владельца: скачать и поделиться публичной ссылкой.
 * Ссылка постоянная: её можно отправлять кому угодно, пока видео хранится.
 * На телефоне «Поделиться» открывает системное меню, на компьютере копирует ссылку.
 */
export function VideoActions({
  orderId,
  shareUrl,
  title,
  compact = false,
}: {
  orderId: string;
  shareUrl: string;
  title: string;
  compact?: boolean;
}) {
  const [note, setNote] = useState<string | null>(null);

  async function share() {
    const result = await shareLink(`${window.location.origin}${shareUrl}`, `Видео «${title}»:`);
    if (result === "copied") setNote("Ссылка скопирована");
    if (result === "failed") setNote("Не удалось скопировать");
  }

  return (
    <div className={compact ? "mt-3" : "mt-5"}>
      <div className="grid grid-cols-2 gap-2">
        <a
          href={orderVideoUrl(orderId, true)}
          download
          className={cx("flex items-center justify-center", primaryButton)}
        >
          Скачать
        </a>
        <button type="button" onClick={() => void share()} className={outlineButton}>
          Поделиться
        </button>
      </div>
      {note && (
        <p role="status" className="mt-2 text-sm text-muted">
          {note}
        </p>
      )}
    </div>
  );
}
