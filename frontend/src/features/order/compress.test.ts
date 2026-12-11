import { describe, expect, it } from "vitest";
import { compressPhoto, targetSize } from "./compress";

describe("сжатие фото", () => {
  it("уменьшает длинную сторону до 2048", () => {
    expect(targetSize(4000, 3000)).toEqual({ w: 2048, h: 1536 });
    expect(targetSize(3024, 4032)).toEqual({ w: 1536, h: 2048 });
  });
  it("не увеличивает маленькие фото", () => {
    expect(targetSize(1200, 900)).toEqual({ w: 1200, h: 900 });
  });
  it("маленький jpeg не трогает", async () => {
    const file = new File([new Uint8Array(1000)], "a.jpg", { type: "image/jpeg" });
    expect(await compressPhoto(file)).toBe(file);
  });
  it("если браузер не смог, отдаёт оригинал", async () => {
    const file = new File([new Uint8Array(900 * 1024)], "a.heic", { type: "image/heic" });
    expect(await compressPhoto(file)).toBe(file);
  });
});
