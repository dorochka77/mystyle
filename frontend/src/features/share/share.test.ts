import { afterEach, expect, test, vi } from "vitest";
import { shareLink } from "@/features/share/share";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("меню отправляет секретную ссылку получателю", async () => {
  const share = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { share });
  expect(await shareLink("https://v.ru/g/secret", "Ваш ролик:")).toBe("shared");
  expect(share).toHaveBeenCalledWith({
    title: "MyFace Style",
    text: "Ваш ролик:",
    url: "https://v.ru/g/secret",
  });
});

test("без меню копируем ссылку на видео, не на шаблон", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  expect(await shareLink("https://v.ru/g/secret", "Ваш ролик:")).toBe("copied");
  expect(writeText).toHaveBeenCalledWith("Ваш ролик: https://v.ru/g/secret");
});

test("отмена отправки не копирует ссылку тайком", async () => {
  const writeText = vi.fn();
  vi.stubGlobal("navigator", {
    share: vi.fn().mockRejectedValue(new DOMException("x", "AbortError")),
    clipboard: { writeText },
  });
  expect(await shareLink("u", "t")).toBe("cancelled");
  expect(writeText).not.toHaveBeenCalled();
});

test("копирование работает и на временном HTTP/IP-адресе", async () => {
  vi.stubGlobal("navigator", {});
  const copy = vi.fn().mockReturnValue(true);
  Object.defineProperty(document, "execCommand", {
    value: copy,
    configurable: true,
  });
  expect(await shareLink("http://127.0.0.1/g/secret", "Ролик:")).toBe("copied");
  expect(copy).toHaveBeenCalledWith("copy");
  expect(document.querySelector("textarea")).toBeNull();
});
