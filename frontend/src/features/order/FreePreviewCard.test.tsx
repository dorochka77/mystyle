import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FreePreviewCard } from "@/features/order/FreePreviewCard";
import type { FreePreview } from "@/features/order/free-preview";
import {
  PHRASE_INTERVAL_MS,
  PREVIEW_ANALYSIS_PHRASES,
  PREVIEW_DRAW_PHRASES,
} from "@/features/order/WaitingMotion";

const BASE_RESULT = {
  face_shape_name: "Прямоугольник",
  face_shape_note: "Вытянутые пропорции, выраженная линия скул и высокий лоб.",
  color_type_name: "Светлая весна",
  color_type_signs: "Тёплый светлый подтон кожи и мягкий естественный контраст.",
  summary: "Мягкий объём у скул смягчит геометрию лица.",
  palette: [
    { name: "Персиковый", hex: "#f4b99d" },
    { name: "Сливочный", hex: "#f5ead6" },
    { name: "Тёплый коралл", hex: "#e88b76" },
    { name: "Светлый хаки", hex: "#b5b08a" },
  ],
  look: {
    cut_name: "Мягкий каскад с чёлкой-шторкой",
    cut_description: "Добавляет объём по бокам и мягко обрамляет скулы.",
    shade_name: "Тёплый пшеничный",
    shade_hex: "#d9b382",
    technique_name: "мягкий балаяж",
  },
  image_url: null as string | null,
};

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("FreePreviewCard", () => {
  it("начальное ожидание: живая смена фраз и честное время без «15–30 секунд»", () => {
    vi.useFakeTimers();
    render(
      <FreePreviewCard
        preview={null}
        loading={true}
        price={200}
        basePrice={200}
        promoCode={null}
        onUnlock={vi.fn()}
      />,
    );

    expect(screen.getByText("Готовим ваш мини-разбор…")).toBeInTheDocument();
    expect(screen.getByText(PREVIEW_ANALYSIS_PHRASES[0])).toBeInTheDocument();
    expect(screen.queryByText(/15–30 секунд/)).not.toBeInTheDocument();
    expect(screen.getByText(/1–2 минуты/)).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(PHRASE_INTERVAL_MS);
    });
    expect(screen.getByText(PREVIEW_ANALYSIS_PHRASES[1])).toBeInTheDocument();
  });

  it("поэтапный показ: в статусе running с текстом сразу показывает типаж и палитру, а вместо фото крутит живой плейсхолдер", () => {
    vi.useFakeTimers();
    const onUnlock = vi.fn();
    const runningPreview: FreePreview = {
      id: "fp-1",
      photo_id: "p-1",
      status: "running",
      limit_reason: null,
      error_code: null,
      result: { ...BASE_RESULT, image_url: null },
    };

    render(
      <FreePreviewCard
        preview={runningPreview}
        loading={true}
        price={200}
        basePrice={200}
        promoCode={null}
        onUnlock={onUnlock}
      />,
    );

    expect(screen.getByText("Ваш типаж")).toBeInTheDocument();
    expect(screen.getByText("Прямоугольник")).toBeInTheDocument();
    expect(screen.getByText("Светлая весна")).toBeInTheDocument();
    expect(screen.getByText("Ваша палитра одежды")).toBeInTheDocument();
    expect(screen.getByText("Мягкий каскад с чёлкой-шторкой")).toBeInTheDocument();
    expect(screen.getByText("Рисуем образ")).toBeInTheDocument();
    expect(screen.getByText(PREVIEW_DRAW_PHRASES[0])).toBeInTheDocument();
    expect(
      screen.queryByAltText("Пример образа на вашем фото с водяным знаком"),
    ).not.toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(PHRASE_INTERVAL_MS);
    });
    expect(screen.getByText(PREVIEW_DRAW_PHRASES[1])).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Открыть все 8 образов и PDF/ }));
    expect(onUnlock).toHaveBeenCalledTimes(1);
  });

  it("готовый мини-разбор: показывает фото образа и длинные названия типажа", () => {
    const readyPreview: FreePreview = {
      id: "fp-2",
      photo_id: "p-2",
      status: "succeeded",
      limit_reason: null,
      error_code: null,
      result: {
        ...BASE_RESULT,
        face_shape_name: "Перевёрнутый треугольник",
        image_url: "/api/photos/p-2/free-preview/image",
      },
    };

    render(
      <FreePreviewCard
        preview={readyPreview}
        loading={false}
        price={200}
        basePrice={200}
        promoCode={null}
        onUnlock={vi.fn()}
      />,
    );

    expect(screen.getByText("Перевёрнутый треугольник")).toBeInTheDocument();
    expect(screen.getByText("Светлая весна")).toBeInTheDocument();
    const img = screen.getByAltText("Пример образа на вашем фото с водяным знаком");
    expect(img).toHaveAttribute("src", "/api/photos/p-2/free-preview/image");
    expect(screen.queryByText("Рисуем образ")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Поделиться в сторис/ })).toBeInTheDocument();
  });

  it("готовый мини-разбор с исходным фото: показывает ползунок До / После и без точек ·", () => {
    const readyPreview: FreePreview = {
      id: "fp-2b",
      photo_id: "p-2",
      status: "succeeded",
      limit_reason: null,
      error_code: null,
      result: {
        ...BASE_RESULT,
        image_url: "/api/photos/p-2/free-preview/image",
      },
    };

    const { container } = render(
      <FreePreviewCard
        preview={readyPreview}
        loading={false}
        price={200}
        basePrice={200}
        promoCode={null}
        sourcePhotoUrl="/api/photos/p-2/frame"
        onUnlock={vi.fn()}
      />,
    );

    expect(screen.getByRole("slider", { name: "Сравнение до и после" })).toBeInTheDocument();
    expect(container.textContent).not.toContain("·");
  });

  it.each([
    ["device_limit", /Лимит бесплатного мини-разбора закончился/],
    ["face_duplicate", /Лимит бесплатного мини-разбора закончился/],
    ["ip_rate_limit", /Лимит бесплатного мини-разбора закончился/],
    ["daily_budget", /Дневной лимит бесплатного мини-разбора закончился/],
  ] as const)("лимит (%s): вместо пустоты прямое сообщение и кнопка полного разбора", (reason, re) => {
    const onUnlock = vi.fn();
    const { container } = render(
      <FreePreviewCard
        preview={{
          id: "fp-3",
          photo_id: "p-3",
          status: "limited",
          limit_reason: reason,
          error_code: null,
          result: null,
        }}
        loading={false}
        price={200}
        basePrice={200}
        promoCode={null}
        onUnlock={onUnlock}
      />,
    );
    expect(container.textContent?.trim()).not.toBe("");
    expect(screen.getByText(re)).toBeInTheDocument();
    const btn = screen.getByRole("button", { name: /Открыть все 8 образов и PDF/ });
    fireEvent.click(btn);
    expect(onUnlock).toHaveBeenCalledTimes(1);
  });

  it("сбой мини-разбора: вместо пустоты сообщение «недоступен» и кнопка полного разбора", () => {
    const onUnlock = vi.fn();
    const { container } = render(
      <FreePreviewCard
        preview={{
          id: "fp-4",
          photo_id: "p-4",
          status: "failed",
          limit_reason: null,
          error_code: "error",
          result: null,
        }}
        loading={false}
        price={200}
        basePrice={200}
        promoCode={null}
        onUnlock={onUnlock}
      />,
    );
    expect(container.textContent?.trim()).not.toBe("");
    expect(screen.getByText(/Бесплатный мини-разбор сейчас недоступен/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Открыть все 8 образов и PDF/ }));
    expect(onUnlock).toHaveBeenCalledTimes(1);
  });

  it("P0: сохраняет полную палитру, 7 примеров, 2 скрина PDF, переносит сторис внутрь карточки и шлёт free_preview_image_viewed один раз", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    const readyPreview: FreePreview = {
      id: "fp-p0",
      photo_id: "p-p0",
      status: "succeeded",
      limit_reason: null,
      error_code: null,
      result: {
        ...BASE_RESULT,
        image_url: "/api/photos/p-p0/free-preview/image",
      },
    };

    const { container } = render(
      <FreePreviewCard
        preview={readyPreview}
        loading={false}
        price={200}
        basePrice={200}
        promoCode={null}
        onUnlock={vi.fn()}
      />,
    );

    // Полная палитра (все 4 цвета) сохранена
    expect(screen.getByText("Персиковый")).toBeInTheDocument();
    expect(screen.getByText("Сливочный")).toBeInTheDocument();
    expect(screen.getByText("Тёплый коралл")).toBeInTheDocument();
    expect(screen.getByText("Светлый хаки")).toBeInTheDocument();

    // 7 примеров образов (look-2..look-8) и честная подпись
    expect(screen.getByText("Примеры образов из полного разбора")).toBeInTheDocument();
    const teaserImgs = container.querySelectorAll('img[src^="/sample/look-"]');
    expect(teaserImgs.length).toBe(7);

    // 2 превью страниц PDF
    expect(container.querySelector('img[src="/sample/pdf-preview-1.webp"]')).toBeTruthy();
    expect(container.querySelector('img[src="/sample/pdf-preview-2.webp"]')).toBeTruthy();
    expect(screen.getByText(/Скажи мастеру/)).toBeInTheDocument();

    // Кнопка «Поделиться в сторис» внутри <article>, а главная CTA — снаружи ниже
    const article = container.querySelector("article")!;
    const shareBtn = screen.getByRole("button", { name: /Поделиться в сторис/ });
    const ctaBtn = screen.getByRole("button", { name: /Открыть все 8 образов и PDF/ });
    expect(article.contains(shareBtn)).toBe(true);
    expect(article.contains(ctaBtn)).toBe(false);

    // Событие free_preview_image_viewed отправляется ровно один раз при загрузке картинки
    const previewImg = screen.getByAltText("Пример образа на вашем фото с водяным знаком");
    fireEvent.load(previewImg);
    fireEvent.load(previewImg);
    const viewedCalls = fetchSpy.mock.calls.filter(
      ([u, init]) =>
        u === "/api/funnel" &&
        typeof init?.body === "string" &&
        init.body.includes("free_preview_image_viewed"),
    );
    expect(viewedCalls.length).toBe(1);
  });
});
