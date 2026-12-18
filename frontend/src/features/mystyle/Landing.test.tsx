import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Landing, RAZBOR_PATH } from "@/features/mystyle/Landing";

test("лендинг чистый: крупный заголовок, 200 ₽, CTA без лишней воды, без точек · и без бирюзы", () => {
  const { container } = render(<Landing />);
  const title = screen.getByRole("heading", { level: 1 });
  expect(title).toHaveTextContent(/какие стрижки/i);
  expect(title.className).toMatch(/lg:text-hero/);
  expect([...title.querySelectorAll("span.whitespace-nowrap")].map((n) => n.textContent)).toEqual(
    expect.arrayContaining(["стрижки", "окрашивания", "идут именно вам"]),
  );
  expect(title.closest("section")?.className).toMatch(/lg:grid-cols-hero/);

  const cta = screen.getByRole("link", { name: /Пробный разбор бесплатно/ });
  expect(cta.getAttribute("href")).toBe(RAZBOR_PATH);

  const hero = title.closest("section");
  expect(screen.getByLabelText("Полный разбор 200 ₽")).toHaveTextContent("Полный разбор 200 ₽");
  expect(hero).not.toHaveTextContent(/Попробовать бесплатно/);
  expect(hero).toHaveTextContent(/200/);
  expect(hero).toHaveTextContent(/₽/);
  expect(hero).not.toHaveTextContent(/Персональный разбор по одной фотографии/i);
  expect(hero).not.toHaveTextContent(/Сначала бесплатный мини-разбор/i);
  expect(screen.queryByLabelText("Состав полного разбора")).toBeNull();
  expect(container.innerHTML).not.toContain("bg-mint");
  expect(container.textContent).not.toContain("·");

  expect(screen.getByRole("heading", { name: /Так выглядит разбор/ })).toBeTruthy();
  expect(screen.queryByText(/Пример на вымышленной модели/i)).toBeNull();
  expect(document.querySelectorAll("img").length).toBeGreaterThanOrEqual(10);
  expect(screen.getByLabelText("Сетка образов").querySelectorAll("img")).toHaveLength(9);
  expect(screen.getByText(/Скажи мастеру/)).toBeTruthy();
  expect(screen.getByText("Гайд по макияжу")).toBeTruthy();
  expect(screen.getByText("PDF на A4")).toBeTruthy();
});
