import { btnGhost } from "@/features/admin/styles";

/** Скачать пример из админки: сервер отдаёт файл с заголовком «сохранить как». */
export function DownloadLink({ href, label = "Скачать видео" }: { href: string; label?: string }) {
  return (
    <a href={href} download className={`${btnGhost} justify-self-start`}>
      {label}
    </a>
  );
}
