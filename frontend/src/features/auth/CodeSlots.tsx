"use client";

import { useState } from "react";
import { cx } from "@/shared/ui/styles";

const LENGTH = 6;

/** Код из любого текста: «1\t2\t3…», «123 456», «Код: 123456» → «123456». */
export function digitsOf(text: string): string {
  const run = text.match(/\d{6}/);
  return (run ? run[0] : text.replace(/\D/g, "")).slice(0, LENGTH);
}

/**
 * Код из письма шестью прочерками. Под прочерками одно настоящее поле:
 * так работают вставка всего кода, подстановка из письма на телефоне
 * (one-time-code) и экранные дикторы.
 */
export function CodeSlots({
  id,
  value,
  disabled,
  onChange,
}: {
  id: string;
  value: string;
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  const [focused, setFocused] = useState(false);
  const active = focused ? Math.min(value.length, LENGTH - 1) : -1;
  const full = value.length === LENGTH;

  return (
    <div className="relative mt-3 flex gap-3">
      {Array.from({ length: LENGTH }, (_, i) => {
        const digit = value[i];
        const current = i === active && !(full && i === LENGTH - 1 && digit);
        return (
          <div
            key={i}
            aria-hidden
            className={cx(
              "flex h-16 flex-1 items-end justify-center border-b-4 pb-2 font-display text-section transition-colors",
              current ? "border-accent" : digit ? "border-ink" : "border-stone",
            )}
          >
            {digit ??
              (current && (
                <span className="mb-1 h-8 w-0.5 animate-pulse bg-accent" />
              ))}
          </div>
        );
      })}
      <input
        id={id}
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="\d{6}"
        value={value}
        disabled={disabled}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        onChange={(e) => onChange(digitsOf(e.target.value))}
        onPaste={(e) => {
          // В письме каждая цифра в своей ячейке: при копировании между ними
          // попадают табы и переносы. Берём из вставки только цифры кода.
          e.preventDefault();
          onChange(digitsOf(e.clipboardData.getData("text")));
        }}
        className="absolute inset-0 h-full w-full cursor-text bg-transparent text-transparent caret-transparent opacity-0 outline-none selection:bg-transparent"
        autoFocus
      />
    </div>
  );
}
