import type { ReactNode } from "react";
import { cx } from "@/shared/ui/styles";
const TONES = {
  muted: "bg-line text-muted", accent: "bg-accent/15 text-accent", danger: "bg-danger/10 text-danger", warning: "bg-warning/15 text-warning", success: "bg-success/15 text-success", solid: "bg-ink text-paper", outline: "border border-ink",
};
export function StatusBadge({ children, tone, compact = false }: { children: ReactNode; tone: keyof typeof TONES; compact?: boolean }) {
  return <span className={cx("shrink-0 rounded-pill text-xs font-semibold", compact ? "px-2.5 py-0.5" : "px-3 py-1", TONES[tone])}>{children}</span>;
}
