"use client";

import { useId } from "react";
import { compactOutlineButton, cx } from "@/shared/ui/styles";

/** Native picker and keyboard interaction, without browser-localized visible chrome. */
export function FileUpload({
  label, context, accept, multiple = false, disabled = false,
  describedBy, invalid, onFiles,
}: {
  label: string;
  context?: string;
  accept: string;
  multiple?: boolean;
  disabled?: boolean;
  describedBy?: string;
  invalid?: boolean;
  onFiles: (files: File[]) => void;
}) {
  const id = useId();
  return (
    <label
      htmlFor={id}
      className={cx(
        "file-upload inline-flex items-center justify-center",
        compactOutlineButton,
        disabled ? "cursor-not-allowed opacity-40" : "cursor-pointer",
      )}
    >
      <input
        id={id}
        type="file"
        className="sr-only"
        accept={accept}
        multiple={multiple}
        disabled={disabled}
        aria-label={context ? `${label}: ${context}` : label}
        aria-describedby={describedBy}
        aria-invalid={invalid || undefined}
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          event.target.value = "";
          if (!disabled && files.length) onFiles(files);
        }}
      />
      <span aria-hidden="true">{label}</span>
    </label>
  );
}
