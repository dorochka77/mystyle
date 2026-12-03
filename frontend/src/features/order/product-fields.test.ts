import { describe, expect, it } from "vitest";
import {
  fieldValue,
  publicFields,
  validField,
  type ProductInput,
} from "@/features/order/product-fields";
const date: ProductInput = {
  type: "date",
  key: "date",
  label: "Дата",
  min_date: "2020-01-01",
  max_date: "2030-12-31",
};
describe("универсальные переменные", () => {
  it.each(["2024-02-29", "2020-01-01", "2030-12-31"])(
    "принимает дату %s",
    (value) => expect(validField(date, value)).toBe(true),
  );
  it.each([
    "",
    "2023-02-29",
    "2026-02-30",
    "2019-12-31",
    "2031-01-01",
    "2026-1-1",
    "0000-01-01",
  ])("отклоняет дату %s", (value) =>
    expect(validField(date, value)).toBe(false),
  );
  it("различает отсутствие значения и явно очищенный default", () => {
    const field: ProductInput = {
      type: "text",
      key: "text",
      label: "Текст",
      max_len: 10,
      min_len: 3,
      default: "Hello",
    };
    expect(fieldValue(field, {})).toBe("Hello");
    expect(fieldValue(field, { text: "" })).toBe("");
    expect(validField(field, "ab")).toBe(false);
    expect(validField(field, "")).toBe(false);
    expect(validField({ ...field, required: false }, "")).toBe(true);
    expect(validField(field, "a".repeat(11))).toBe(false);
  });
  it("не принимает унаследованное свойство объекта за введённое значение", () => {
    expect(
      fieldValue(
        {
          type: "text",
          key: "constructor",
          label: "Текст",
          max_len: 10,
          default: "Hello",
        },
        {},
      ),
    ).toBe("Hello");
  });
  it("не раскрывает внутренние значения вариантов в форме", () => {
    const fields = publicFields([
      {
        type: "choice",
        key: "hero",
        label: "Герой",
        options: [{ label: "Космонавт", value: "SECRET" }],
      },
    ]);
    expect(fields[0]).toMatchObject({ options: ["Космонавт"] });
    expect(JSON.stringify(fields)).not.toContain("SECRET");
    expect(validField(fields[0]!, "SECRET")).toBe(false);
    expect(validField(fields[0]!, "Космонавт")).toBe(true);
  });
});
