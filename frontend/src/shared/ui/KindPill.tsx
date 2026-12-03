/** Приглушённая таблетка типа товара — рядом с названием, не ось витрины. */
export function KindPill({ kind }: { kind?: "photo" | "video" }) {
  return (
    <span className="inline-flex shrink-0 items-center rounded-pill border border-line px-2 py-0.5 text-caption font-medium text-muted">
      {kind === "photo" ? "фото" : "видео"}
    </span>
  );
}
