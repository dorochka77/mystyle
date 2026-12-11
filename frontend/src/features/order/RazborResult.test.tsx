import { fireEvent, render, screen } from "@testing-library/react";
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
  regenerations_left: 0,
  regenerating: [],
  image_versions: {},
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
    expect(screen.getByRole("heading", { name: "Овал" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Светлая весна" })).toBeTruthy();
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

  it("галерея: тап по образу открывает его во весь экран, Esc закрывает", () => {
    const studio: Razbor = {
      ...razbor,
      image_variants: ["studio_1", "studio_2"],
      report: {
        ...razbor.report,
        looks: [1, 2].map((i) => ({
          key: `studio_${i}`,
          cut: { id: "bob", name: "Боб" },
          shade: { id: "honey", name: "Мёд", hex: "#C99A4E" },
          technique: { id: "airtouch", name: "Эйртач" },
        })),
      },
    };
    render(<RazborResult orderId="o1" razbor={studio} />);
    fireEvent.click(screen.getAllByRole("button", { name: /Открыть во весь экран/ })[1]!);
    const dialog = screen.getByRole("dialog", { name: "Образы во весь экран" });
    expect(dialog.textContent).toContain("2 / 2");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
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
    expect(screen.getByRole("region", { name: "Галерея образов" })).toBeTruthy();
    expect(screen.getAllByText(/Скажи мастеру/)).toHaveLength(2);
    expect(screen.getByAltText("Образ 1").getAttribute("src")).toBe("/api/orders/o1/razbor/images/studio_1");
    expect(screen.getByAltText("Сейчас").getAttribute("src")).toBe("/api/orders/o1/razbor/images/portrait");
    expect(screen.getAllByText(/Эйртач на базе оттенка «Мёд» \(уровень 5\), стрижка боб\./)).toHaveLength(1);
    expect(screen.getAllByText(/2-3 визита/)).toHaveLength(2);
    expect(screen.getAllByText(/Ровный срез\. Подчёркивает скулы\./, { selector: "p" })).toHaveLength(2);
    expect(screen.queryByText("Стрижки в ваших оттенках")).toBeNull();
    expect(screen.queryByText("Стрижки, которые вам подойдут")).toBeNull();
    // Сверху галерея, PDF в самом низу страницы.
    const article = screen.getByRole("region", { name: "Галерея образов" }).closest("article")!;
    expect(article.lastElementChild?.textContent).toContain("Скачать PDF");
  });

  it("помечает образ по запросу клиента", () => {
    const studio: Razbor = {
      ...razbor,
      image_variants: ["studio_1", "studio_2"],
      report: {
        ...razbor.report,
        looks: [
          {
            key: "studio_1",
            requested: true,
            requested_mismatch: true,
            cut: { id: "cascade", name: "Каскад", description: "Слои" },
            shade: { id: "golden_blonde", name: "Золотистый блонд", hex: "#E8C56B", level: 8 },
            technique: { id: "airtouch", name: "Эйртач", note: "Пряди" },
          },
          {
            key: "studio_2",
            cut: { id: "bob", name: "Боб", description: "Срез" },
            shade: { id: "honey", name: "Мёд", hex: "#C99A4E", level: 5 },
            technique: { id: "airtouch", name: "Эйртач", note: "Пряди" },
          },
        ],
      },
    };
    render(<RazborResult orderId="o1" razbor={studio} />);
    expect(screen.getAllByText("По вашему запросу")).toHaveLength(1);
    expect(screen.getByText("запрос")).toBeTruthy();
    expect(screen.getByText(/по цветотипу оттенок может быть не самым выгодным/)).toBeTruthy();
    expect(screen.getByText(/Эйртач на базе оттенка «Золотистый блонд»/).className).toMatch(/break-words/);
  });

  it("в плашках образов длинные слова переносятся", () => {
    const withOutfits: Razbor = {
      ...razbor,
      report: {
        ...razbor.report,
        outfits: [
          {
            id: "work",
            occasion: "Работа",
            title: "Деловой образ",
            items: [],
            why: "подчёркивает выразительный",
          },
        ],
      },
    };
    render(<RazborResult orderId="o1" razbor={withOutfits} />);
    const plaque = screen.getByText("подчёркивает выразительный");
    expect(plaque.className).toMatch(/break-words/);
    expect(plaque.className).toMatch(/hyphens-auto/);
  });

  it("кнопка перегенерации: остаток, статус пока рисуется, на нуле исчезает", () => {
    const look = (key: string, cut: string) => ({
      key,
      cut: { id: cut, name: cut, description: "" },
      shade: { id: "honey", name: "Мёд", hex: "#C99A4E", level: 5 },
      technique: { id: "airtouch", name: "Эйртач", note: "" },
    });
    const studio: Razbor = {
      ...razbor,
      image_variants: ["studio_1", "studio_2"],
      regenerations_left: 2,
      regenerating: ["studio_1"],
      image_versions: { studio_1: "studio_1-ab12cd34", studio_2: "studio_2" },
      report: { ...razbor.report, looks: [look("studio_1", "Боб"), look("studio_2", "Каскад")] },
    };
    const { unmount } = render(<RazborResult orderId="o1" razbor={studio} />);
    expect(screen.getAllByRole("button", { name: /Перегенерировать образ/ })).toHaveLength(1);
    expect(screen.getByText(/2 из 3/)).toBeTruthy();
    expect(screen.getByRole("status").textContent).toMatch(/Рисуем образ заново/);
    expect(screen.getByAltText("Образ 1").getAttribute("src")).toBe(
      "/api/orders/o1/razbor/images/studio_1?v=studio_1-ab12cd34",
    );
    unmount();
    render(<RazborResult orderId="o1" razbor={{ ...studio, regenerations_left: 0, regenerating: [] }} />);
    expect(screen.queryByRole("button", { name: /Перегенерировать образ/ })).toBeNull();
  });

  it("цвета на её лице: накидки из палитры и из «лучше не у лица»", () => {
    const withDrape: Razbor = {
      ...razbor,
      image_variants: ["cut_bob", "drape"],
      report: {
        ...razbor.report,
        color_type: {
          name: "Светлая весна",
          palette: [{ name_ru: "Персиковый", hex: "#FFCBA4" }, { name_ru: "Коралловый", hex: "#FF7F66" }],
          avoid: [{ name_ru: "Чёрный", hex: "#111111" }],
        },
      },
    };
    const { container } = render(<RazborResult orderId="o1" razbor={withDrape} />);
    expect(screen.getByText("Эти цвета тебе идут")).toBeTruthy();
    expect(screen.getByText("А эти лучше не у лица")).toBeTruthy();
    expect(screen.getByText("коралловый")).toBeTruthy();
    const fills = [...container.querySelectorAll("svg path")].map((p) => p.getAttribute("fill"));
    expect(fills).toEqual(expect.arrayContaining(["#FFCBA4", "#FF7F66", "#111111"]));
    expect(container.querySelector('img[src="/api/orders/o1/razbor/images/drape"]')).toBeTruthy();
  });
});
