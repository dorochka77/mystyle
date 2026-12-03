import type { ReactNode } from "react";
import { dangerButton, compactOutlineButton } from "@/shared/ui/styles";

/** Подтверждение в содержимом страницы, без модального окна. */
export function ConfirmPanel({
  title,
  children,
  confirmLabel,
  busy = false,
  onConfirm,
  onClose,
}: {
  title: string;
  children?: ReactNode;
  confirmLabel: string;
  busy?: boolean;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <div role="group" aria-label={title} className="grid gap-3 border-t border-line pt-4">
      <h3 className="font-semibold">{title}</h3>
      {children && <div className="max-w-prose text-sm text-muted">{children}</div>}
      <div className="flex flex-wrap gap-2">
        <button type="button" className={compactOutlineButton} autoFocus disabled={busy} onClick={onClose}>
          Отмена
        </button>
        <button type="button" className={dangerButton} disabled={busy} onClick={onConfirm}>
          {confirmLabel}
        </button>
      </div>
    </div>
  );
}
