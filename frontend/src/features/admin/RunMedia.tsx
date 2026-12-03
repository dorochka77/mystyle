import { downloadUrl, runFrameUrl, runVideoUrl, type StudioRun } from "@/features/admin/admin";
import { DownloadLink } from "@/features/admin/DownloadLink";
import { ResultMedia } from "@/shared/ui/ResultMedia";

/** Видео или кадр генерации, если они уже есть. Свой плеер, не системные контролы. */
export function RunMedia({ run }: { run: StudioRun }) {
  if (run.video_ready)
    return (
      <div className="grid w-full max-w-sample gap-2">
        <ResultMedia
          kind={run.kind}
          src={runVideoUrl(run.id)}
          poster={run.frame_ready ? runFrameUrl(run.id) : undefined}
          label={run.kind === "photo" ? "Готовое фото" : "Готовое видео"}
          className={run.kind === "photo" ? "aspect-photo w-full" : "aspect-portrait w-full"}
        />
        <DownloadLink href={downloadUrl(runVideoUrl(run.id))} />
      </div>
    );
  if (run.frame_ready)
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={runFrameUrl(run.id)}
        alt="Кадр генерации"
        className="aspect-portrait w-full max-w-sample rounded-card object-cover opacity-60"
      />
    );
  return <p className="text-sm text-muted">Видео нет</p>;
}
