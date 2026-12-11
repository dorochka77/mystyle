"use client";
import { useEffect, useState } from "react";
import { cx, primaryButton } from "@/shared/ui/styles";

const NAME = "myfacestyle-razbor.pdf";

/** iPhone и iPad открывают PDF в просмотре, и «Поделиться» там шлёт ссылку, а не файл. */
function isIOS(): boolean {
  if (typeof navigator === "undefined") return false;
  const ua = navigator.userAgent;
  return /iPad|iPhone|iPod/.test(ua) || (ua.includes("Macintosh") && navigator.maxTouchPoints > 1);
}

async function load(href: string): Promise<File | null> {
  try {
    const res = await fetch(href, { credentials: "include" });
    return res.ok ? new File([await res.blob()], NAME, { type: "application/pdf" }) : null;
  } catch {
    return null;
  }
}

/** Сохранить сам файл: с blob-ссылки iPhone предлагает «Загрузить» в Файлы, без просмотра по ссылке. */
function save(file: File) {
  const url = URL.createObjectURL(file);
  const a = document.createElement("a");
  a.href = url;
  a.download = NAME;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

const canShareFile = (f: File) => typeof navigator.canShare === "function" && navigator.canShare({ files: [f] });

/** На iPhone отдаём документ: меню «Поделиться» с файлом (нужен HTTPS), иначе загрузка файла. */
export function PdfButton({ href }: { href: string }) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    // Новый адрес значит новый PDF: старый файл больше не отдаём.
    setFile(null);
    if (!isIOS()) return;
    let alive = true;
    void load(href).then((f) => alive && f && setFile(f));
    return () => {
      alive = false;
    };
  }, [href]);

  const onClick = (e: React.MouseEvent<HTMLAnchorElement>) => {
    if (!isIOS()) return;
    e.preventDefault();
    if (file) {
      if (canShareFile(file)) navigator.share({ files: [file] }).catch(() => undefined);
      else save(file);
      return;
    }
    if (busy) return;
    setBusy(true);
    void load(href).then((f) => {
      setBusy(false);
      if (!f) return;
      setFile(f);
      save(f);
    });
  };

  return (
    <a href={href} download={NAME} onClick={onClick} className={cx("mx-auto mt-6 flex w-fit print:hidden", primaryButton)}>
      {busy ? "Готовлю PDF…" : "Скачать PDF"}
    </a>
  );
}
