import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Landing, RAZBOR_PATH } from "@/features/mystyle/Landing";

test("лендинг показывает цену 200 ₽ без лишних подписей, состав, мини-разбор и без бирюзы", () => {
  const { container } = render(<Landing />);
  const title = screen.getByRole("heading", { level: 1 });
  expect(title).toHaveTextContent(/какие стрижки/i);
  expect(title.className).toMatch(/lg:text-hero/);
  expect([...title.querySelectorAll("span.whitespace-nowrap")].map((n) => n.textContent)).toEqual(
    expect.arrayContaining(["стрижки", "окрашивания", "идут именно вам"]),
  );
  expect(title.closest("section")?.className).toMatch(/lg:grid-cols-hero/);

  const cta = screen.getByRole("link", { name: /Попробовать бесплатно/ });
  expect(cta.getAttribute("href")).toBe(RAZBOR_PATH);

  const hero = title.closest("section");
  expect(hero).toHaveTextContent(/200/);
  expect(hero).toHaveTextContent(/₽/);
  expect(hero).not.toHaveTextContent(/разово, без подписки/i);
  expect(hero).not.toHaveTextContent(/промокод применён/i);
  expect(hero).toHaveTextContent(/бесплатный мини-разбор/i);
  expect(screen.getByLabelText("Состав полного разбора")).toHaveTextContent(/8 образов/);
  expect(screen.getByLabelText("Состав полного разбора")).toHaveTextContent(/PDF на A4/);
  expect(container.innerHTML).not.toContain("bg-mint");

  expect(screen.getByRole("heading", { name: /Так выглядит разбор/ })).toBeTruthy();
  expect(document.querySelectorAll("img").length).toBeGreaterThanOrEqual(10);
  expect(screen.getByLabelText("Сетка образов").querySelectorAll("img")).toHaveLength(9);
  expect(screen.getByText(/Скажи мастеру/)).toBeTruthy();
  expect(screen.getByText("Гайд по макияжу")).toBeTruthy();
  expect(screen.getAllByText(/PDF на A4/).length).toBeGreaterThanOrEqual(2);
});
