import type { ReactNode } from "react";

import { cx } from "@/shared/ui/styles";

/** Сообщение об ошибке: читается скринридером сразу (role="alert"). */
export function ErrorText({
  children,
  className,
  id,
}: {
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <p
      id={id}
      role="alert"
      className={cx("text-sm font-semibold text-danger", className)}
    >
      {children}
    </p>
  );
}
