import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Landing, RAZBOR_PATH } from "@/features/mystyle/Landing";

test("лендинг не называет цену, показывает пример разбора и ведёт на загрузку фото", () => {
  render(<Landing />);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/какие стрижки/i);
  const cta = screen.getByRole("link", { name: /Сделать разбор/ });
  expect(cta.getAttribute("href")).toBe(RAZBOR_PATH);
  expect(screen.queryByText(/199/)).toBeNull();
  expect(screen.getByRole("heading", { name: /Так выглядит разбор/ })).toBeTruthy();
  expect(document.querySelectorAll("img").length).toBeGreaterThanOrEqual(10);
  expect(screen.getByLabelText("Сетка образов").querySelectorAll("img")).toHaveLength(9);
  expect(screen.getByText(/Скажи мастеру/)).toBeTruthy();
  expect(screen.getByText("Гайд по макияжу")).toBeTruthy();
  expect(screen.getByText("PDF на A4")).toBeTruthy();
});
