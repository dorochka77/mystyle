import { expect, it } from "vitest";
import { DRAWING_AT_ONCE, milestonesOf } from "@/features/order/RazborProgress";
import type { Razbor } from "@/features/order/razbor";

const drawing = (done: number, total = 8) =>
  ({ status: "running", step: "draw", images_done: done, images_total: total, image_variants: [] }) as unknown as Razbor;

it("рисование ещё без картинок: полоса ползёт дальше 42%, пока рисуются первые три", () => {
  const { floor, ceil } = milestonesOf(drawing(0));
  expect(floor).toBe(35);
  expect(ceil).toBe(Math.round(35 + DRAWING_AT_ONCE * 7.5 - 1));
  expect(ceil).toBeGreaterThan(50);
});

it("потолок не обгоняет готовые картинки плюс те, что рисуются, и не доходит до 100", () => {
  expect(milestonesOf(drawing(3)).ceil).toBe(Math.round(35 + 6 * 7.5 - 1));
  expect(milestonesOf(drawing(7)).ceil).toBeLessThanOrEqual(97);
  expect(milestonesOf(drawing(7)).floor).toBeLessThan(milestonesOf(drawing(7)).ceil);
});
