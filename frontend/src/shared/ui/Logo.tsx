// Логотип MyFace Style: «MyFace/Style», слэш цветом акцента.
import { cx } from "./styles";

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cx("inline-flex items-baseline font-display font-black leading-none tracking-display", className)} aria-label="MyFace Style">
      <span aria-hidden>MyFace</span>
      <span aria-hidden className="text-accent">/</span>
      <span aria-hidden>Style</span>
    </span>
  );
}
