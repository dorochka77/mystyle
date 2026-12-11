import { render, screen } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { OrderStatus } from "@/features/order/OrderStatus";

const ORDER = {
  id: "o1",
  status: "generating",
  product_slug: "razbor",
  product_title: "Разбор лица и стиля",
  duration_s: 0,
  amount_rub: 199,
  photo_id: "p1",
  share_url: "/g/secret",
  payment: { status: "succeeded", confirmation_url: null },
  test_mode: false,
  video_ready: false,
};

const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

function stubApi(razbor: unknown, status = 200) {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) =>
      Promise.resolve(url.includes("/razbor") ? reply(razbor, status) : reply(ORDER)),
    ),
  );
}

afterEach(() => vi.unstubAllGlobals());

test("идёт рисование: четыре шага, счётчик и готовые картинки миниатюрами", async () => {
  stubApi({
    status: "running",
    step: "draw",
    images_done: 3,
    images_total: 7,
    image_variants: ["cut_a", "cut_b", "cut_c"],
  });
  render(<OrderStatus id="o1" />);
  expect(await screen.findByText("Делаем ваш разбор")).toBeInTheDocument();
  expect(screen.getAllByRole("listitem").filter((li) => li.dataset.state)).toHaveLength(4);
  expect(screen.getByText("3 из 7")).toBeInTheDocument();
  expect(screen.getByText("Проверяем фото").closest("li")).toHaveAttribute("data-state", "done");
  expect(screen.getByText(/Рисуем стрижки/).closest("li")).toHaveAttribute("data-state", "now");
  expect(screen.getByText(/Собираем разбор/).closest("li")).toHaveAttribute("data-state", "next");
  const imgs = screen.getAllByRole("img");
  expect(imgs).toHaveLength(3);
  expect(imgs[0]!.getAttribute("src")).toBe("/api/orders/o1/razbor/images/cut_a");
  const bar = screen.getByRole("progressbar");
  expect(Number(bar.getAttribute("aria-valuenow"))).toBeGreaterThanOrEqual(61);
  expect(Number(bar.getAttribute("aria-valuenow"))).toBeLessThan(70);
  expect(screen.queryByText("Делаем разбор")).not.toBeInTheDocument();
});

test("фото не подошло: понятная причина и просьба переснять", async () => {
  stubApi({
    status: "failed",
    step: "check",
    images_done: 0,
    images_total: 0,
    image_variants: [],
    retake_reason: "too_dark",
  });
  render(<OrderStatus id="o1" />);
  expect(await screen.findByText("Нужно другое фото")).toBeInTheDocument();
  expect(screen.getByText(/На фото темно/)).toBeInTheDocument();
});

test("заказ без разбора остаётся обычным: ответ «не найден» экран не ломает", async () => {
  stubApi({ error: { code: "not_found" } }, 404);
  render(<OrderStatus id="o1" />);
  expect(await screen.findByText("Делаем разбор")).toBeInTheDocument();
  expect(screen.queryByText("Делаем ваш разбор")).not.toBeInTheDocument();
});
