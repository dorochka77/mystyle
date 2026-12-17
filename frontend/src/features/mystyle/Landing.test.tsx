import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Landing, RAZBOR_PATH } from "@/features/mystyle/Landing";

test("лендинг показывает цену 200 ₽, состав, бесплатный мини-разбор и ведёт на загрузку фото", () => {
  render(<Landing />);
  const title = screen.getByRole("heading", { level: 1 });
  expect(title).toHaveTextContent(/какие стрижки/i);
  expect(title.className).toMatch(/lg:text-hero/);
  expect([...title.querySelectorAll("span.whitespace-nowrap")].map((n) => n.textContent)).toEqual(
    expect.arrayContaining(["стрижки", "окрашивания", "идут именно вам"]),
  );
  expect(title.closest("section")?.className).toMatch(/lg:grid-cols-hero/);

  const cta = screen.getByRole("link", { name: /Попробовать бесплатно/ });
  expect(cta.getAttribute("href")).toBe(RAZBOR_PATH);

  // Цена 200 ₽ и состав полного разбора видны сразу на первом экране.
  const hero = title.closest("section");
  expect(hero).toHaveTextContent(/200 ₽/);
  expect(hero).toHaveTextContent(/бесплатный мини-разбор/i);
  expect(screen.getByLabelText("Состав полного разбора")).toHaveTextContent(/8 образов/);
  expect(screen.getByLabelText("Состав полного разбора")).toHaveTextContent(/PDF на A4/);

  expect(screen.getByRole("heading", { name: /Так выглядит разбор/ })).toBeTruthy();
  expect(document.querySelectorAll("img").length).toBeGreaterThanOrEqual(10);
  expect(screen.getByLabelText("Сетка образов").querySelectorAll("img")).toHaveLength(9);
  expect(screen.getByText(/Скажи мастеру/)).toBeTruthy();
  expect(screen.getByText("Гайд по макияжу")).toBeTruthy();
  expect(screen.getAllByText(/PDF на A4/).length).toBeGreaterThanOrEqual(2);
});
