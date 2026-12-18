"use client";

import { useState } from "react";
import { renderStoryCard, type StoryCardInput } from "@/features/order/story-card";
import { cx, secondaryButton } from "@/shared/ui/styles";

type Props = StoryCardInput & {
  label?: string;
  className?: string;
};

const FILE_NAME = "myfacestyle-story.png";

function triggerDownload(blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = FILE_NAME;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * Кнопка генерации карточки 9:16 для сторис: на телефоне открывает системное меню «Поделиться»,
 * на десктопе или при отсутствии Web Share Files — сразу скачивает PNG.
 */
export function ShareStoryButton({
  label = "Поделиться в сторис (9:16)",
  className,
  ...card
}: Props) {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (card.images.length === 0) return null;

  const onShare = async () => {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const blob = await renderStoryCard(card);
      const file = new File([blob], FILE_NAME, { type: "image/png" });
      const nav = typeof navigator !== "undefined" ? navigator : null;
      const canShareFile = Boolean(
        nav &&
          typeof nav.canShare === "function" &&
          typeof nav.share === "function" &&
          nav.canShare({ files: [file] }),
      );

      if (canShareFile && nav) {
        try {
          await nav.share({
            files: [file],
            title: "Мой разбор стиля на MyFace Style",
          });
          setNotice("Карточка 9:16 готова");
          return;
        } catch (err) {
          if (err instanceof DOMException && err.name === "AbortError") {
            return;
          }
          // Если системное меню не открылось — скачиваем файл напрямую.
        }
      }

      triggerDownload(blob);
      setNotice("Карточка 9:16 сохранена");
    } catch {
      setError("Не получилось собрать карточку. Попробуйте ещё раз.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={cx("print:hidden", className)}>
      <button
        type="button"
        disabled={busy}
        onClick={onShare}
        className={cx(
          "flex w-full items-center justify-center gap-2.5 text-sm shadow-pop-sm",
          secondaryButton,
        )}
      >
        <svg
          viewBox="0 0 24 24"
          aria-hidden
          className="size-4 shrink-0 fill-none stroke-ink"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M4 12v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7" />
          <path d="M16 6l-4-4-4 4" />
          <path d="M12 2v13" />
        </svg>
        <span>{busy ? "Собираем карточку 9:16…" : label}</span>
      </button>
      {notice && (
        <p role="status" className="mt-2 text-center text-xs font-semibold text-muted">
          {notice}
        </p>
      )}
      {error && (
        <p role="alert" className="mt-2 text-center text-xs font-semibold text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
