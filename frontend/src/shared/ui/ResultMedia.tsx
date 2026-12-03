/* eslint-disable @next/next/no-img-element -- готовое фото отдаётся по подписанной ссылке S3 */
import { VideoPlayer } from "@/shared/ui/VideoPlayer";
import { cx } from "@/shared/ui/styles";

export type MediaKind = "video" | "photo";

/** Слова интерфейса для фото-шаблона: «видео» → «фото» (оба среднего рода). */
export function wordsFor(kind: MediaKind | undefined) {
  return (text: string) =>
    kind === "photo" ? text.replace(/Видео/g, "Фото").replace(/видео/g, "фото") : text;
}

/** Результат или пример шаблона: картинка для фото, плеер для видео. */
export function ResultMedia({
  kind,
  src,
  poster,
  label,
  autoPlay,
  className,
}: {
  kind: MediaKind | undefined;
  src: string;
  poster?: string;
  label: string;
  autoPlay?: boolean;
  className?: string;
}) {
  if (kind === "photo") {
    return (
      <img
        src={src}
        alt={label}
        className={cx("block rounded-media bg-media object-cover", className)}
      />
    );
  }
  return (
    <VideoPlayer label={label} src={src} poster={poster} autoPlay={autoPlay} className={className} />
  );
}
