"use client";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { cx } from "@/shared/ui/styles";

export type SelectOption = { value: string; label: string; hint?: string; disabled?: boolean };

/**
 * Выпадающий список в стиле сайта вместо системного <select>.
 * Кнопка открывает список; стрелки, Enter/пробел, Escape и Tab работают как у обычного списка.
 */
export function Select({
  value,
  options,
  onChange,
  className,
  disabled = false,
  placeholder = "Выберите",
  id,
  "aria-label": ariaLabel,
}: {
  value: string;
  options: readonly SelectOption[];
  onChange: (value: string) => void;
  className?: string;
  disabled?: boolean;
  placeholder?: string;
  id?: string;
  "aria-label"?: string;
}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const listId = useId();
  const selected = options.find((o) => o.value === value);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  function show() {
    const index = options.findIndex((o) => o.value === value);
    setActive(index < 0 ? 0 : index);
    setOpen(true);
  }
  function pick(option: SelectOption | undefined) {
    if (!option || option.disabled) return;
    setOpen(false);
    if (option.value !== value) onChange(option.value);
  }
  function step(delta: number) {
    if (!options.length) return;
    let next = active;
    for (let i = 0; i < options.length; i++) {
      next = (next + delta + options.length) % options.length;
      if (!options[next]?.disabled) break;
    }
    setActive(next);
  }
  function onKey(e: KeyboardEvent<HTMLButtonElement>) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) show();
      else step(e.key === "ArrowDown" ? 1 : -1);
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (open) pick(options[active]);
      else show();
    } else if (e.key === "Escape" && open) {
      e.preventDefault();
      setOpen(false);
    } else if (e.key === "Tab") {
      setOpen(false);
    }
  }

  return (
    <div ref={root} className="relative">
      <button
        type="button"
        id={id}
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-activedescendant={open ? `${listId}-${active}` : undefined}
        disabled={disabled}
        onClick={() => (open ? setOpen(false) : show())}
        onKeyDown={onKey}
        className={cx(className, "flex items-center justify-between gap-2 text-left")}
      >
        <span className={cx("truncate", !selected && "text-muted")}>{selected?.label ?? placeholder}</span>
        <svg aria-hidden viewBox="0 0 20 20" className={cx("size-4 flex-none text-muted transition-transform", open && "rotate-180")}>
          <path d="M5 8l5 5 5-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      {open && (
        <ul
          id={listId}
          role="listbox"
          aria-label={ariaLabel}
          className="absolute top-full left-0 z-40 mt-1 max-h-72 min-w-full overflow-auto rounded-action border border-line bg-raised p-1 shadow-glow"
        >
          {options.map((option, index) => (
            <li
              key={option.value}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={option.value === value}
              aria-disabled={option.disabled || undefined}
              onMouseEnter={() => setActive(index)}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(option)}
              className={cx(
                "flex cursor-pointer items-baseline justify-between gap-4 rounded-thumb px-3 py-2 text-sm whitespace-nowrap",
                index === active && "bg-card",
                option.value === value && "font-semibold text-accent",
                option.disabled && "cursor-not-allowed opacity-50",
              )}
            >
              <span>{option.label}</span>
              {option.hint && <span className="text-xs font-normal text-muted">{option.hint}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
