import { fireEvent, render, screen } from "@testing-library/react";
import { HomeView } from "@/features/catalog/HomeView";
import type { Product } from "@/features/catalog/api";

const card = (
  slug: string,
  title: string,
  price_rub: number,
  kind: Product["kind"] = "video",
  category_slug = "memories",
  category_name = "Воспоминания",
): Product => ({
  slug,
  title,
  description: "",
  duration_s: 10,
  price_rub,
  poster_url: "/api/products/x/poster",
  example_url: "/api/products/x/example",
  preview_url: "/api/products/x/preview",
  kind,
  category_slug,
  category_name,
  category_sort_order: 1,
});
const two = [card("rain", "Под дождём", 300), card("noir", "Кино-нуар", 250)];

test("главная по умолчанию открывает видео и про цену не говорит", () => {
  render(<HomeView products={two} />);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
    "Сделайте видео со своим лицом",
  );
  expect(screen.getByRole("tab", { name: "Видео" })).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("tab", { name: "Фото" })).toHaveAttribute("aria-selected", "false");
  expect(screen.queryByText(/₽/)).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Под дождём/ })).toBeInTheDocument();
});

test("если API недоступен, честно пишем об этом", () => {
  render(<HomeView products={null} />);
  expect(screen.getByText(/временно недоступны/)).toBeInTheDocument();
});

test("вкладки делят витрину: свои категории у видео и у фото", () => {
  render(
    <HomeView
      products={[
        card("rain", "Под дождём", 300, "video", "trendy", "Тренды"),
        card("card", "Открытка", 200, "photo", "portrety", "Портреты"),
      ]}
    />,
  );
  expect(screen.getByRole("heading", { level: 2, name: "Тренды" })).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Портреты" })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Под дождём/ })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /Открытка/ })).not.toBeInTheDocument();
  expect(screen.queryByText("видео")).not.toBeInTheDocument();
  expect(screen.queryByText("фото")).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Фото" }));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
    "Сделайте фото со своим лицом",
  );
  expect(screen.getByRole("tab", { name: "Фото" })).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("heading", { level: 2, name: "Портреты" })).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Тренды" })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Открытка/ })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /Под дождём/ })).not.toBeInTheDocument();
  expect(document.getElementById("portrety")).not.toBeNull();
});
