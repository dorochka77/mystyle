"use client";
import { useEffect, useRef, type ReactNode } from "react";

import { compactOutlineButton, dangerButton } from "@/shared/ui/styles";

/**
 * Подтверждение необратимого действия на нативном <dialog>: showModal() сам
 * блокирует фон, держит фокус внутри, закрывается по Esc и возвращает фокус
 * на кнопку, которая его открыла.
 */
export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  busy = false,
  onConfirm,
  onClose,
}: {
  open: boolean;
  title: string;
  children?: ReactNode;
  confirmLabel: string;
  busy?: boolean;
  onConfirm: () => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    // Старые браузеры и тестовая среда без showModal() получают обычный открытый диалог.
    if (open && !dialog.open) {
      if (typeof dialog.showModal === "function") dialog.showModal();
      else dialog.setAttribute("open", "");
    }
    if (!open && dialog.open) {
      if (typeof dialog.close === "function") dialog.close();
      else dialog.removeAttribute("open");
    }
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-label={title}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current && !busy) onClose();
      }}
      className="m-auto w-full max-w-settings rounded-card bg-card p-6 text-ink backdrop:bg-media/70"
    >
      <h3 className="font-display text-lead">{title}</h3>
      {children && <div className="mt-3 text-sm text-muted">{children}</div>}
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" className={compactOutlineButton} autoFocus onClick={onClose}>
          Отмена
        </button>
        <button type="button" disabled={busy} className={dangerButton} onClick={onConfirm}>
          {confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
