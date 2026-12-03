import { expect, test } from "vitest";
import { judgeFaces, sharpness } from "@/features/order/face";

const frame = { width: 1000, height: 1500 };

test("одно крупное лицо подходит", () => {
  expect(judgeFaces([{ width: 300, height: 360 }], frame)).toBe("ok");
});

test("без лица, с несколькими лицами и с мелким лицом — отказ", () => {
  expect(judgeFaces([], frame)).toBe("none");
  expect(judgeFaces([{ width: 300, height: 300 }, { width: 200, height: 200 }], frame)).toBe("many");
  expect(judgeFaces([{ width: 60, height: 70 }], frame)).toBe("small");
});

test("резкость: шахматка резкая, ровная заливка — нет", () => {
  const size = 16;
  const flat = new Float32Array(size * size).fill(128);
  const sharp = flat.map((_, i) => ((i % size) + Math.floor(i / size)) % 2 ? 255 : 0);
  expect(sharpness(flat, size)).toBe(0);
  expect(sharpness(sharp, size)).toBeGreaterThan(1000);
});
