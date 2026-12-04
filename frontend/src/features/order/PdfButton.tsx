"use client";
import { useEffect, useState } from "react";
import { cx, primaryButton } from "@/shared/ui/styles";

const NAME = "myfacestyle-razbor.pdf";

/** iPhone и iPad открывают PDF в просмотре даже при attachment, поэтому там отдаём файл в меню «Поделиться». */
function isIOS(): boolean {
  if (typeof navigator === "undefined") return false;
  const ua = navigator.userAgent;
  return /iPad|iPhone|iPod/.test(ua) || (ua.includes("Macintosh") && navigator.maxTouchPoints > 1);
}

export function PdfButton({ href }: { href: string }) {
  const [file, setFile] = useState<File | null>(null);

  useEffect(() => {
    if (!isIOS() || typeof navigator.canShare !== "function") return;
    let alive = true;
    fetch(href, { credentials: "include" })
      .then((res) => (res.ok ? res.blob() : null))
      .then((blob) => {
        if (!alive || !blob) return;
        const f = new File([blob], NAME, { type: "application/pdf" });
        if (navigator.canShare({ files: [f] })) setFile(f);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [href]);

  const onClick = (e: React.MouseEvent<HTMLAnchorElement>) => {
    if (!file) return;
    e.preventDefault();
    navigator.share({ files: [file], title: "Разбор MyFace Style" }).catch(() => undefined);
  };

  return (
    <a href={href} download={NAME} onClick={onClick} className={cx("mx-auto mt-6 flex w-fit print:hidden", primaryButton)}>
      Скачать PDF
    </a>
  );
}
