"use client";

import {
  fieldValue,
  type PhotoValues,
  type ProductInput,
} from "@/features/order/product-fields";
import { PhotoFieldInput } from "@/features/order/PhotoFieldInput";
import { formInput, formLabel } from "@/shared/ui/styles";
import { Select } from "@/shared/ui/Select";

/** Один и тот же набор контролов для заказа и проверки в админке. */
export function ProductInputs({
  fields,
  inputs,
  setInputs,
  photoInputs = {},
  setPhotoInputs,
  onBusy,
  disabled,
}: {
  photoInputs?: PhotoValues;
  setPhotoInputs?: (values: PhotoValues) => void;
  onBusy?: (busy: boolean) => void;
  disabled?: boolean;
  fields: ProductInput[];
  inputs: Record<string, string>;
  setInputs: (inputs: Record<string, string>) => void;
}) {
  if (!fields.length) return null;
  return (
    <div className="my-4 grid gap-4">
      {fields.map((field) => {
        if (field.type === "photo")
          return setPhotoInputs ? (
            <fieldset key={field.key} className={formLabel}>
              <legend className={field.count === 1 ? "sr-only" : undefined}>
                {field.label}
                {field.required === false ? " (необязательно)" : ""}
              </legend>
              {field.help_text && (
                <p className="text-sm text-muted">{field.help_text}</p>
              )}
              <PhotoFieldInput
                field={field}
                value={photoInputs[field.key] ?? []}
                onChange={(ids) =>
                  setPhotoInputs({ ...photoInputs, [field.key]: ids })
                }
                disabled={disabled}
                onBusy={onBusy}
              />
            </fieldset>
          ) : null;
        const value = fieldValue(field, inputs);
        const common = {
          className: formInput,
          disabled,
          value,
          required: field.required !== false,
          "aria-label": field.label,
          onChange: (
            event: React.ChangeEvent<
              HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
            >,
          ) => setInputs({ ...inputs, [field.key]: event.target.value }),
        };
        return (
          <label key={field.key} className={formLabel}>
            <span>
              {field.label}
              {field.required === false && (
                <span className="font-normal text-muted"> (необязательно)</span>
              )}
            </span>
            {field.type === "choice" ? (
              <Select
                className={formInput}
                disabled={disabled}
                value={value}
                placeholder="Выберите вариант"
                options={field.options.map((option) => ({ value: option, label: option }))}
                onChange={(next) => setInputs({ ...inputs, [field.key]: next })}
              />
            ) : field.type === "date" ? (
              <input
                {...common}
                type="date"
                min={field.min_date ?? undefined}
                max={field.max_date ?? undefined}
              />
            ) : field.multiline ? (
              <textarea
                {...common}
                rows={4}
                minLength={field.min_len}
                maxLength={field.max_len}
                placeholder={field.placeholder}
              />
            ) : (
              <input
                {...common}
                type="text"
                minLength={field.min_len}
                maxLength={field.max_len}
                placeholder={field.placeholder}
              />
            )}
            {field.help_text && (
              <span className="font-normal text-muted">{field.help_text}</span>
            )}
            {field.type === "text" && (
              <span className="text-xs font-normal text-muted">
                {value.length} / {field.max_len}
              </span>
            )}
          </label>
        );
      })}
    </div>
  );
}
