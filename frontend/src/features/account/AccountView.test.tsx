import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { nav } from "@/features/order/orders";
import { AccountView } from "@/features/account/AccountView";

type Reply = { status: number; body: unknown };

function server(routes: Record<string, Reply>) {
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${url}`;
    const reply = routes[key];
    if (!reply) throw new Error(`нет ответа для ${key}`);
    return new Response(
      reply.status === 204 ? null : JSON.stringify(reply.body),
      { status: reply.status },
    );
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => vi.restoreAllMocks());

const ME = { status: 200, body: { email: "me@example.com" } };

test("кабинет показывает почту и заказы со ссылками", async () => {
  server({
    "GET /api/auth/me": ME,
    "GET /api/orders?limit=20&offset=0": {
      status: 200,
      body: {
        total: 2,
        limit: 20,
        offset: 0,
        items: [
          {
            id: "o1",
            status: "paid",
            product_title: "Кино-нуар",
            duration_s: 15,
            amount_rub: 300,
            created_at: "2026-11-22T10:00:00Z",
            share_url: "/g/a",
            video_ready: false,
          },
          {
            id: "o2",
            status: "fulfilled",
            product_title: "Под дождём",
            duration_s: 10,
            amount_rub: 250,
            created_at: "2026-11-23T10:00:00Z",
            share_url: "/g/b",
            video_ready: true,
          },
        ],
      },
    },
  });
  render(<AccountView />);
  expect(await screen.findByText("me@example.com")).toBeInTheDocument();
  expect(await screen.findByText("Кино-нуар")).toBeInTheDocument();
  expect(screen.getByText("Оплачен")).toBeInTheDocument();
  expect(screen.getByText(/300 ₽/)).toBeInTheDocument();
  expect(screen.queryByText(/15\s+с/)).not.toBeInTheDocument();
  // Скачать и поделиться — только на странице заказа, не в списке.
  expect(screen.queryByRole("link", { name: "Скачать" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Поделиться" })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Кино-нуар/ })).toHaveAttribute("href", "/orders/o1");
  expect(screen.getByRole("link", { name: /Под дождём/ })).toHaveAttribute("href", "/orders/o2");
});

test("без видео предлагаем выбрать шаблон", async () => {
  server({
    "GET /api/auth/me": ME,
    "GET /api/orders?limit=20&offset=0": { status: 200, body: { items: [], total: 0, limit: 20, offset: 0 } },
  });
  render(<AccountView />);
  expect(await screen.findByText(/Разборов пока нет/)).toBeInTheDocument();
});

test("гость видит форму входа", async () => {
  server({
    "GET /api/auth/me": { status: 401, body: { detail: "login_required" } },
  });
  render(<AccountView />);
  expect(await screen.findByText(/Войдите по почте/)).toBeInTheDocument();
  expect(screen.getByLabelText(/почт/i)).toBeInTheDocument();
});

test("«Выйти» завершает сессию и ведёт на главную", async () => {
  const fetch = server({
    "GET /api/auth/me": ME,
    "GET /api/orders?limit=20&offset=0": { status: 200, body: { items: [], total: 0, limit: 20, offset: 0 } },
    "POST /api/auth/logout": { status: 204, body: null },
  });
  const go = vi.spyOn(nav, "go").mockImplementation(() => {});
  render(<AccountView />);
  fireEvent.click(await screen.findByRole("button", { name: "Выйти" }));
  await waitFor(() => expect(go).toHaveBeenCalledWith("/"));
  expect(fetch).toHaveBeenCalledWith(
    "/api/auth/logout",
    expect.objectContaining({ method: "POST" }),
  );
});

test("не выдаём отказ выхода за завершённую сессию", async () => {
  server({
    "GET /api/auth/me": ME,
    "GET /api/orders?limit=20&offset=0": { status: 200, body: { items: [], total: 0, limit: 20, offset: 0 } },
    "POST /api/auth/logout": { status: 403, body: { detail: "csrf_failed" } },
  });
  const go = vi.spyOn(nav, "go").mockImplementation(() => {});
  render(<AccountView />);
  fireEvent.click(await screen.findByRole("button", { name: "Выйти" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/Сессия устарела/);
  expect(go).not.toHaveBeenCalled();
  expect(screen.getByText("me@example.com")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Выйти" })).toBeEnabled();
});
