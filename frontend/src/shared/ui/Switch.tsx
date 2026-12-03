import type { ReactNode } from "react";

/** Переключатель «вкл/выкл»: настоящий чекбокс с role="switch" и видимым ползунком. */
export function Switch({
  checked,
  disabled,
  onChange,
  children,
}: {
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
  children: ReactNode;
}) {
  return (
    <label className="flex items-center gap-3 text-sm font-semibold">
      <input
        type="checkbox"
        role="switch"
        className="peer sr-only"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span
        aria-hidden
        className="relative h-6 w-11 rounded-pill bg-stone transition-colors peer-checked:bg-accent peer-focus-visible:shadow-focus peer-disabled:opacity-50 after:absolute after:top-0.5 after:left-0.5 after:size-5 after:rounded-pill after:bg-ink after:transition-transform peer-checked:after:translate-x-5"
      />
      {children}
    </label>
  );
}
