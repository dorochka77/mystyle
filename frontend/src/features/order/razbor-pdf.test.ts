import { describe, expect, it } from "vitest";
import { pdfVersion, razborPdfUrl } from "@/features/order/razbor";

describe("адрес PDF разбора", () => {
  it("меняется после перерисовки и готового набора оттенков", () => {
    const before = pdfVersion({ studio_1: "a", studio_2: "b" });
    expect(pdfVersion({ studio_2: "b", studio_1: "a" })).toBe(before);
    expect(pdfVersion({ studio_1: "c", studio_2: "b" })).not.toBe(before);
    expect(pdfVersion({ studio_1: "a", studio_2: "b", studio_1_c1: "d" })).not.toBe(before);
    expect(razborPdfUrl("o1", before)).toBe(`/api/orders/o1/razbor/pdf?v=${before}`);
    expect(razborPdfUrl("o1")).toBe("/api/orders/o1/razbor/pdf");
  });
});
