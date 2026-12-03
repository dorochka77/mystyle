import type { ReactNode } from "react";

/** One safe-area-aware purchase action surface, with screen-specific content inside. */
export function BottomActions({ children }: { children: ReactNode }) {
  return <div className="fixed inset-x-0 bottom-0 border-t border-line bg-paper px-page-gutter pt-3 pb-safe-action">{children}</div>;
}
