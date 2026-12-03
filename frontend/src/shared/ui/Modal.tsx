"use client";
import { useEffect, useRef, type ReactNode } from "react";

/**
 * Общее модальное окно на нативном <dialog>: блокирует фон, ловит Esc,
 * на телефоне тоже остаётся окном (почти на всю ширину, с прокруткой).
 */
export function Modal({
  open,
  title,
  children,
  footer,
  onClose,
}: {
  open: boolean;
  title: string;
  children?: ReactNode;
  footer?: ReactNode;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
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
      aria-labelledby="modal-title"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
      className="m-auto w-modal max-w-settings max-h-modal overflow-y-auto rounded-card bg-card p-6 text-ink backdrop:bg-media/70"
    >
      <div className="flex items-start justify-between gap-3">
        <h3 id="modal-title" className="font-display text-lead">
          {title}
        </h3>
        <button
          type="button"
          aria-label="Закрыть"
          onClick={onClose}
          className="-mr-1 grid size-8 flex-none place-items-center rounded-pill text-muted hover:bg-raised hover:text-ink"
        >
          <span aria-hidden>×</span>
        </button>
      </div>
      {children && <div className="mt-5">{children}</div>}
      {footer && <div className="mt-5 flex flex-wrap justify-end gap-2">{footer}</div>}
    </dialog>
  );
}
