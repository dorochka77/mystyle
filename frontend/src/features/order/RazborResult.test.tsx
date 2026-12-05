import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RazborResult } from "@/features/order/RazborResult";
import type { Razbor } from "@/features/order/razbor";

const razbor: Razbor = {
  status: "succeeded",
  step: "done",
  images_done: 2,
  images_total: 2,
  expired: false,
  image_variants: ["cut_bob", "color_honey"],
  report: {
    summary: "Мягкий светлый образ",
    face_shape: { name: "Овал", signs: "Лоб и челюсть почти равны" },
    color_type: { name: "Светлая весна", palette: [{ name_ru: "Персиковый", hex: "#FFCBA4" }] },
    haircuts: [{ id: "bob", name: "Боб", reason: "Подчёркивает скулы" }],
    hair_colors: [{ id: "honey", name: "Мёд", hex: "#C99A4E", reason: "Тёплый", technique: { id: "airtouch", name: "Эйртач", note: "Тонкие пряди." } }],
    clothing: { necklines: ["V-образный"], earrings: ["гвоздики"], glasses: [] },
  },
};

describe("RazborResult", () => {
  it("показывает форму лица, цветотип, стрижки с картинками и одежду", () => {
    render(<RazborResult orderId="o1" razbor={razbor} />);
    expect(screen.getByText("Форма лица: Овал")).toBeTruthy();
    expect(screen.getByText("Цветотип: Светлая весна")).toBeTruthy();
    expect(screen.getByAltText("Боб").getAttribute("src")).toBe("/api/orders/o1/razbor/images/cut_bob");
    expect(screen.getByAltText("Мёд")).toBeTruthy();
    expect(screen.getByText("Эйртач")).toBeTruthy();
    expect(screen.getByText(/V-образный/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Скачать PDF" }).getAttribute("href")).toBe("/api/orders/o1/razbor/pdf");
  });

  it("показывает каждую стрижку в каждом оттенке", () => {
    const looks = { ...razbor, image_variants: ["cut_bob", "look_bob__honey"] };
    render(<RazborResult orderId="o1" razbor={looks} />);
    expect(screen.getByText("Стрижки в ваших оттенках")).toBeTruthy();
    expect(screen.getByAltText("Боб, Мёд").getAttribute("src")).toBe(
      "/api/orders/o1/razbor/images/look_bob__honey",
    );
    expect(screen.queryByAltText("Мёд")).toBeNull();
  });

  it("не рисует секцию стрижек, если их нет", () => {
    render(<RazborResult orderId="o1" razbor={{ ...razbor, report: { face_shape: {}, color_type: {} } }} />);
    expect(screen.queryByText("Стрижки, которые вам подойдут")).toBeNull();
  });

  it("новый отчёт: восемь образов с фразой для мастера, без старых сеток и нарядов", () => {
    const studio: Razbor = {
      ...razbor,
      image_variants: ["studio_1", "studio_2"],
      report: {
        ...razbor.report,
        hair_level: 3,
        outfits: [{ title: "Наряд" }],
        looks: [1, 2, 3].map((i) => ({
          key: `studio_${i}`,
          cut: { id: "bob", name: "Боб", description: "Ровный срез" },
          shade: { id: "honey", name: "Мёд", hex: "#C99A4E", level: 3 + i * 2 },
          technique: { id: "airtouch", name: "Эйртач", note: "Тонкие пряди" },
        })),
      },
    };
    render(<RazborResult orderId="o1" razbor={studio} />);
    expect(screen.getByText("2 образов под тебя")).toBeTruthy();
    expect(screen.getAllByText(/Скажи мастеру/)).toHaveLength(2);
    expect(screen.getByAltText("Образ 1").getAttribute("src")).toBe("/api/orders/o1/razbor/images/studio_1");
    expect(screen.getByAltText("Сейчас").getAttribute("src")).toBe("/api/orders/o1/razbor/images/portrait");
    expect(screen.getAllByText(/Эйртач на базе оттенка «Мёд» \(уровень 5\), стрижка боб\./)).toHaveLength(1);
    expect(screen.getAllByText(/2-3 визита/)).toHaveLength(2);
    expect(screen.getAllByText(/Ровный срез\. Подчёркивает скулы\./, { selector: "p" })).toHaveLength(2);
    expect(screen.queryByText("Стрижки в ваших оттенках")).toBeNull();
    expect(screen.queryByText("Стрижки, которые вам подойдут")).toBeNull();
  });
});
