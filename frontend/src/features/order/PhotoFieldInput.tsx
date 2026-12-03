"use client";
import { ErrorText } from "@/shared/ui/ErrorText";
/* eslint-disable @next/next/no-img-element -- private normalized source, cookie authorized */
import { useId, useState } from "react";
import { uploadPhoto, precheck, ACCEPTED_TYPES } from "@/features/order/photos";
import type { PhotoVariable } from "@/features/order/product-fields";
import { FileUpload } from "@/shared/ui/FileUpload";
import { checkFace, FACE_MESSAGES } from "@/features/order/face";

export function PhotoFieldInput({
  field,
  value,
  onChange,
  disabled,
  onBusy,
}: {
  field: PhotoVariable;
  value: string[];
  onChange: (ids: string[]) => void;
  disabled?: boolean;
  onBusy?: (busy: boolean) => void;
}) {
  const id = useId();
  const statusId = `${id}-status`;
  const orderId = `${id}-order`;
  const errorId = `${id}-error`;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function add(files: File[]) {
    if (!files.length || busy || disabled) return;
    if (files.length + value.length > field.count)
      return setError(`Можно добавить ещё ${field.count - value.length} фото. Всего нужно ${field.count}.`);
    const problem = files.map(precheck).find(Boolean);
    if (problem) return setError(problem);
    setBusy(true);
    onBusy?.(true);
    setError(null);
    const next = [...value];
    for (const file of files) {
      const result = await uploadPhoto(file);
      if (!result.ok) {
        setError(result.message);
        break;
      }
      const checked = await checkFace(`/api/photos/${result.photo.id}/image`);
      // Фото для нескольких людей (семья, пара): несколько и мелкие лица — норма.
      const verdict =
        field.group && (checked === "many" || checked === "small") ? "ok" : checked;
      const faceProblem = FACE_MESSAGES[verdict as keyof typeof FACE_MESSAGES];
      if (faceProblem) {
        setError(faceProblem);
        break;
      }
      next.push(result.photo.id);
    }
    onChange(next);
    setBusy(false);
    onBusy?.(false);
  }
  function move(index: number, step: number) {
    const next = [...value];
    [next[index], next[index + step]] = [next[index + step]!, next[index]!];
    onChange(next);
  }
  return (
    <div className="space-y-2">
      <p id={statusId} role="status" className="text-sm text-muted">
        {value.length} / {field.count} фото.{busy && (field.group ? " Загружаем…" : " Загружаем и проверяем лицо…")}
      </p>
      {field.count > 1 && (
        <p id={orderId} className="text-sm text-muted">
          Фото будут использованы по порядку номеров. Меняйте порядок кнопками
          «Выше» и «Ниже».
        </p>
      )}
      <FileUpload
        label="Выбрать фото"
        context={field.label.toLowerCase() === "фото" ? undefined : field.label}
        accept={ACCEPTED_TYPES.join(",")}
        multiple={field.count > 1}
        disabled={busy || disabled || value.length >= field.count}
        describedBy={[statusId, field.count > 1 && orderId, error && errorId].filter(Boolean).join(" ")}
        invalid={Boolean(error)}
        onFiles={(files) => void add(files)}
      />
      <ol
        className="flex flex-wrap gap-3"
        aria-label={`${field.label}: порядок фото`}
      >
        {value.map((id, index) => (
          <li
            key={id}
            className="w-32 space-y-1 rounded-card border border-line p-2"
          >
            <img
              src={`/api/photos/${id}/image`}
              alt={`${field.label}, фото ${index + 1}`}
              className="aspect-square w-full object-contain"
            />
            <span className="text-xs">Фото {index + 1}</span>
            <div className="flex flex-wrap gap-2 text-xs">
              <button
                type="button"
                disabled={busy || disabled || !index}
                aria-label={`Поднять фото ${index + 1} ${field.label}`}
                onClick={() => move(index, -1)}
              >
                Выше
              </button>
              <button
                type="button"
                disabled={busy || disabled || index === value.length - 1}
                aria-label={`Опустить фото ${index + 1} ${field.label}`}
                onClick={() => move(index, 1)}
              >
                Ниже
              </button>
              <button
                type="button"
                disabled={busy || disabled}
                aria-label={`Удалить фото ${index + 1} ${field.label}`}
                onClick={() => onChange(value.filter((_, i) => i !== index))}
              >
                Удалить
              </button>
            </div>
          </li>
        ))}
      </ol>
      {error && <ErrorText id={errorId}>{error}</ErrorText>}
    </div>
  );
}
