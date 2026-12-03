/** Общий контракт конструктора и покупательской формы. Скрытые варианты — только в админке. */
export type FieldCommon = {
  key: string;
  label: string;
  required?: boolean;
  help_text?: string;
};
export type TextVariable = FieldCommon & {
  type: "text";
  multiline?: boolean;
  min_len?: number;
  max_len: number;
  default: string;
  placeholder?: string;
};
export type DateVariable = FieldCommon & {
  type: "date";
  min_date?: string | null;
  max_date?: string | null;
};
export type ChoiceVariable = FieldCommon & {
  type: "choice";
  options: string[];
};
export type PhotoVariable = FieldCommon & { type: "photo"; count: number; group?: boolean };
export type PhotoValues = Record<string, string[]>;
export const MAX_PHOTOS = 30;
export type ProductInput =
  TextVariable | DateVariable | ChoiceVariable | PhotoVariable;
export type ProductField =
  | TextVariable
  | PhotoVariable
  | DateVariable
  | (FieldCommon & {
      type: "choice";
      options: { label: string; value: string }[];
    });
export const MAX_FIELDS = 20;
export const MAX_TEXT_LENGTH = 4000;
export const fieldKeys = (fields: ProductField[]) =>
  fields.map((field) => field.key);
export const fieldValue = (
  field: ProductInput,
  inputs: Record<string, string>,
) =>
  (Object.hasOwn(inputs, field.key) ? inputs[field.key] : undefined) ??
  (field.type === "text" ? field.default : "");

/** Для блокировки оплаты; окончательная проверка и подстановка всегда на сервере. */
export function validField(field: ProductInput, value: string): boolean {
  if (field.type === "photo") return true; // validated by validPhotos, not a scalar
  const text = value.trim();
  if (!text) return field.required === false;
  if (field.type === "text")
    return text.length >= (field.min_len ?? 0) && text.length <= field.max_len;
  if (field.type === "choice") return field.options.includes(text);
  if (text.startsWith("0000-") || !/^\d{4}-\d{2}-\d{2}$/.test(text))
    return false;
  const date = new Date(`${text}T00:00:00Z`);
  return (
    !Number.isNaN(date.valueOf()) &&
    date.toISOString().slice(0, 10) === text &&
    (!field.min_date || text >= field.min_date) &&
    (!field.max_date || text <= field.max_date)
  );
}

export const publicFields = (fields: ProductField[]): ProductInput[] =>
  fields.map((field) =>
    field.type === "choice"
      ? { ...field, options: field.options.map((option) => option.label) }
      : field,
  );

export function validPhotos(fields: ProductInput[], values: PhotoValues) {
  return fields.every(
    (field) =>
      field.type !== "photo" ||
      (values[field.key]?.length ?? 0) === field.count ||
      (field.required === false && !values[field.key]?.length),
  );
}
