import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Landing, RAZBOR_PATH } from "@/features/mystyle/Landing";

test("лендинг временно показывает 199 ₽ для модерации Robokassa и ведёт на загрузку фото", () => {
  render(<Landing />);
  const title = screen.getByRole("heading", { level: 1 });
  expect(title).toHaveTextContent(/какие стрижки/i);
  expect(title.className).toMatch(/lg:text-hero/);
  expect([...title.querySelectorAll("span.whitespace-nowrap")].map((n) => n.textContent)).toEqual(
    expect.arrayContaining(["стрижки", "окрашивания", "идут именно вам"]),
  );
  expect(title.closest("section")?.className).toMatch(/lg:grid-cols-hero/);
  const cta = screen.getByRole("link", { name: /Сделать разбор/ });
  expect(cta.getAttribute("href")).toBe(RAZBOR_PATH);
  expect(screen.getAllByText(/199/).length).toBeGreaterThanOrEqual(1);
  expect(screen.getByRole("heading", { name: /Так выглядит разбор/ })).toBeTruthy();
  expect(document.querySelectorAll("img").length).toBeGreaterThanOrEqual(10);
  expect(screen.getByLabelText("Сетка образов").querySelectorAll("img")).toHaveLength(9);
  expect(screen.getByText(/Скажи мастеру/)).toBeTruthy();
  expect(screen.getByText("Гайд по макияжу")).toBeTruthy();
  expect(screen.getByText("PDF на A4")).toBeTruthy();
});
