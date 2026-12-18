"use client";
import { ErrorText } from "@/shared/ui/ErrorText";
/* eslint-disable @next/next/no-img-element -- private normalized source, cookie authorized */
import { useEffect, useId, useRef, useState } from "react";
import { uploadPhoto, precheck, readPicked, ACCEPTED_TYPES } from "@/features/order/photos";
import { compressPhoto } from "@/features/order/compress";
import type { PhotoVariable } from "@/features/order/product-fields";
import { FileUpload } from "@/shared/ui/FileUpload";
import { PhotoSilhouette } from "@/features/order/PhotoSilhouette";
import { PHOTO_CHECK_PHRASES, WaitingPhraseLine } from "@/features/order/WaitingMotion";
import { cx } from "@/shared/ui/styles";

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
  const busyRef = useRef(false);
  const uploadAbortRef = useRef<AbortController | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => () => uploadAbortRef.current?.abort(), []);
  async function add(files: File[], replace = false) {
    if (!files.length || busyRef.current || busy || disabled) return;
    if (!replace && files.length + value.length > field.count)
      return setError(`Можно добавить ещё ${field.count - value.length} фото. Всего нужно ${field.count}.`);
    const problem = files.map(precheck).find(Boolean);
    if (problem) return setError(problem);
    // Читаем файлы в память сразу, пока выбор ещё жив: позже Safari может их не отдать.
    const picked = readPicked(files);
    busyRef.current = true;
    uploadAbortRef.current?.abort();
    const controller = new AbortController();
    uploadAbortRef.current = controller;
    setBusy(true);
    onBusy?.(true);
    setError(null);
    try {
      const copies = await picked;
      const next = replace ? [] : [...value];
      if (!copies.ok) setError(copies.message);
      for (const file of copies.ok ? copies.files : []) {
        const result = await uploadPhoto(await compressPhoto(file), { signal: controller.signal });
        if (!result.ok) {
          setError(result.message);
          break;
        }
        next.push(result.photo.id);
      }
      if (!replace || next.length) onChange(next);
    } finally {
      if (uploadAbortRef.current === controller) uploadAbortRef.current = null;
      busyRef.current = false;
      setBusy(false);
      onBusy?.(false);
    }
  }
  function move(index: number, step: number) {
    const next = [...value];
    [next[index], next[index + step]] = [next[index + step]!, next[index]!];
    onChange(next);
  }
  const pickerLabel = field.label.toLowerCase() === "фото" ? "Выбрать фото" : `Выбрать фото: ${field.label}`;
  if (field.count === 1) {
    const photoId = value[0];
    const locked = busy || disabled;
    return (
      <div className="flex flex-col items-center gap-3">
        <p id={statusId} role="status" className="sr-only">
          {value.length} / 1 фото.{busy && " Загружаем и проверяем лицо…"}
        </p>
        <label
          className={cx(
            "photo-drop relative grid aspect-photo w-full max-w-64 place-items-center overflow-hidden rounded-card border-heavy border-ink bg-card shadow-pop transition-transform",
            !photoId && "border-dashed",
            locked ? "cursor-wait" : "cursor-pointer hover:-translate-y-0.5",
          )}
        >
          <input
            type="file"
            className="sr-only"
            accept={ACCEPTED_TYPES.join(",")}
            disabled={locked}
            aria-label={pickerLabel}
            aria-describedby={[statusId, error && errorId].filter(Boolean).join(" ")}
            aria-invalid={Boolean(error) || undefined}
            onChange={(event) => {
              const input = event.target;
              const files = Array.from(input.files ?? []).slice(0, 1);
              if (!files.length) return;
              // Сбрасываем выбор только после того, как файл прочитан в память.
              void add(files, true).finally(() => {
                input.value = "";
              });
            }}
          />
          {photoId ? (
            <img
              src={`/api/photos/${photoId}/image`}
              alt={`${field.label}, фото 1`}
              className="absolute inset-0 size-full object-cover"
            />
          ) : (
            <span className="flex flex-col items-center gap-3 px-4 text-center">
              <PhotoSilhouette className="w-28 text-ink opacity-20" />
              <span className="font-extrabold">Нажмите, чтобы загрузить фото</span>
              <span className="text-caption text-muted">JPG, PNG, WEBP или HEIC, лицо анфас</span>
            </span>
          )}
          {busy && (
            <span className="absolute inset-0 flex items-center justify-center bg-card px-4 text-center">
              <span className="rounded-pill border-control border-ink bg-card px-4 py-2 text-sm shadow-pop-sm">
                <WaitingPhraseLine phrases={PHOTO_CHECK_PHRASES} />
              </span>
            </span>
          )}
        </label>
        {photoId && (
          <div className="flex gap-4 text-sm font-extrabold">
            <span className="text-muted">Нажмите на фото, чтобы заменить</span>
            <button
              type="button"
              disabled={locked}
              aria-label={`Удалить фото 1 ${field.label}`}
              className="underline underline-offset-2"
              onClick={() => onChange([])}
            >
              Удалить
            </button>
          </div>
        )}
        {error && <ErrorText id={errorId}>{error}</ErrorText>}
      </div>
    );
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
