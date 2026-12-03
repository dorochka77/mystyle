import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Landing, RAZBOR_PATH } from "@/features/mystyle/Landing";

test("лендинг называет цену и ведёт на загрузку фото", () => {
  render(<Landing />);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/какие стрижки/i);
  const cta = screen.getByRole("link", { name: /Сделать разбор/ });
  expect(cta.getAttribute("href")).toBe(RAZBOR_PATH);
  expect(screen.getByText("199 ₽")).toBeTruthy();
  expect(screen.getByText("PDF на A4")).toBeTruthy();
});
