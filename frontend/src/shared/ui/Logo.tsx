// Логотип MyStyle: смайл + название.
import { cx } from "./styles";

export function FaceMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" aria-hidden className={cx("inline-block shrink-0", className)}>
      <circle cx="32" cy="32" r="29" className="fill-accent" />
      <circle cx="23" cy="27" r="4" className="fill-on-accent" />
      <circle cx="41" cy="27" r="4" className="fill-on-accent" />
      <path d="M20 38q12 12 24 0" strokeWidth="5" strokeLinecap="round" className="fill-none stroke-on-accent" />
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-logo-gap font-display font-bold leading-none", className)} aria-label="MyStyle">
      <FaceMark className="size-logo-mark" />
      <span aria-hidden>MyStyle</span>
    </span>
  );
}
