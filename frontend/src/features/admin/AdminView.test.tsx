import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminView } from "@/features/admin/AdminView";
import type { AdminProduct, ProductField } from "@/features/admin/admin";
import type { Layout } from "@/features/admin/AdminShell";
import { VIDEO_MODELS } from "../../../test/video-models";

function mockFetch(routes: Record<string, { status: number; body: unknown }>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const r =
        routes[url] ??
        (url === "/api/admin/video-models"
          ? { status: 200, body: VIDEO_MODELS }
          : url === "/api/admin/categories"
            ? { status: 200, body: [] }
          : url === "/api/admin/nalog"
            ? {
                status: 200,
                body: {
                  configured: false,
                  status: "not_configured",
                  inn_masked: null,
                  token_expire_in: null,
                  formation: {
                    ready: false,
                    missing: ["NPD_INN", "NPD_PASSWORD"],
                  },
                  delivery: {
                    ready: false,
                    missing: ["SMTP_USER", "SMTP_PASSWORD"],
                  },
                },
              }
          : { status: 404, body: { detail: "not_found" } });
      return new Response(JSON.stringify(r.body), { status: r.status });
    }),
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("AdminView", () => {
  it("без входа просит логин и пароль", async () => {
    mockFetch({
      "/api/admin/me": {
        status: 401,
        body: { detail: "admin_login_required" },
      },
    });
    render(<AdminView />);
    expect(await screen.findByLabelText("Пароль")).toBeInTheDocument();
    expect(screen.getByLabelText("Логин")).toHaveValue("");
  });

  it("Шаблоны открывают шаблон на месте, сбой генерации виден в «Видео» как «Ошибка»", async () => {
    mockFetch({
      "/api/admin/me": { status: 200, body: { admin: true } },
      "/api/admin/products": { status: 200, body: [] },
      "/api/admin/templates": {
        status: 200,
        body: [
          {
            id: 3, slug: "", title: "Кино-нуар", description: "", prompt: "", fields: [],
            generation: { kind: "video", model: "test/model", resolution: "720p", image_mode: "first_frame", audio: true },
            duration_s: 10, price_rub: null, sample_inputs: {}, updated_at: "2026-11-22T12:00:00Z",
          },
        ],
      },
      "/api/admin/studio": {
        status: 200,
        body: {
          provider: "routerai",
          spent_today_rub: 24.8,
          runs: [
            {
              id: "r1", template_id: 3, product_id: null, title: "Кино-нуар", prompt: "film noir",
              duration_s: 10, resolution: "720p", provider: "routerai", model: "test/model",
              status: "failed", cost_rub: 0, error: "rejected:bad",
              created_at: "2026-11-22T12:00:00Z", finished_at: null, video_ready: false, frame_ready: false,
            },
          ],
        },
      },
    });
    render(<AdminView />);
    fireEvent.click(await screen.findByRole("button", { name: "Шаблоны" }));
    fireEvent.click(await screen.findByRole("button", { name: /Кино-нуар/ }));
    // Без цены, адреса, промпта и файла примера товар не создать.
    expect(await screen.findByRole("button", { name: "Создать товар" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Сгенерировать" })).toBeDisabled();
    expect(screen.queryByText(/из 200 ₽/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Назад" }));
    expect(await screen.findByRole("button", { name: /Кино-нуар/ })).toBeInTheDocument();
    expect(within(screen.getByRole("main")).queryByRole("button", { name: "История генераций" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Видео" }));
    const row = await screen.findByRole("button", { name: /Открыть генерацию Кино-нуар/ });
    expect(row).toHaveTextContent("Ошибка");
    fireEvent.click(row);
    expect(await screen.findByText(/Генерация не удалась/)).toBeInTheDocument();
    expect(screen.getByText("Код ошибки: rejected:bad")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Удалить" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Удалить" }));
    expect(screen.getByRole("group", { name: "Удалить эту генерацию?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Отмена" }));
    fireEvent.click(screen.getByRole("button", { name: "Открыть шаблон" }));
    expect(await screen.findByRole("button", { name: "Сгенерировать" })).toBeInTheDocument();
  });
});

const product = (over: Record<string, unknown> = {}) => ({
  id: 7,
  slug: "rain",
  title: "Под дождём",
  description: "Вечерний город",
  prompt: "rain",
  fields: [] as ProductField[],
  generation: { kind: "video", model: "test/model", resolution: "720p", image_mode: "first_frame", audio: true },
  duration_s: 10,
  price_rub: 450,
  example_url: "/api/admin/products/7/example",
  poster_url: "/api/admin/products/7/poster",
  example_inputs: {},
  sort_order: 0,
  is_active: false,
  category_id: null,
  orders: 2,
  created_at: "2026-11-22T12:00:00Z",
  ...over,
}) as AdminProduct;

const testLayout: Layout = (content, options) => (
  <>
    {options?.back && <button type="button" onClick={options.back}>Назад</button>}
    {options?.title && <h1>{options.title}</h1>}
    {options?.toolbar}
    {content}
  </>
);

/** «Видео» сами опрашивают /api/admin/studio; остальные запросы уходят в fn. */
function withStudio(fn: (url: string, init?: RequestInit) => Promise<Response>, runs: unknown[] = []) {
  return vi.fn(async (url: string, init?: RequestInit) =>
    url === "/api/admin/studio"
      ? new Response(JSON.stringify({ provider: "routerai", spent_today_rub: 0, runs }), { status: 200 })
      : url === "/api/admin/categories"
        ? new Response(JSON.stringify([]), { status: 200 })
        : url.endsWith("/checks") && (!init?.method || init.method === "GET")
          ? new Response(JSON.stringify([]), { status: 200 })
          : fn(url, init),
  );
}

describe("Products", () => {
  it("меняет только витринные поля видео", async () => {
    const { Products } = await import("@/features/admin/Products");
    const fn = vi.fn(async (_url: string, init?: RequestInit) =>
      new Response(JSON.stringify(product(JSON.parse(String(init?.body ?? "{}")))), { status: 200 }),
    );
    vi.stubGlobal("fetch", withStudio(fn));
    const onChanged = vi.fn(async () => {});
    render(
      <Products products={[product()]} layout={testLayout} onChanged={onChanged} onCreate={() => {}} onVariant={() => {}} />,
    );
    expect(screen.getByRole("columnheader", { name: "Заказы" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Под дождём/ }));
    expect(screen.queryByLabelText(/Промпт для модели/)).toBeNull();
    fireEvent.change(screen.getByLabelText(/Цена/), { target: { value: "5o0" } });
    expect(screen.getByText("Новая цена действует только для новых заказов.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    const [url, init] = fn.mock.calls[0]!;
    expect(url).toBe("/api/admin/products/7");
    expect(init?.method).toBe("PATCH");
    expect(Object.keys(JSON.parse(String(init?.body))).sort()).toEqual(
      ["category_id", "description", "price_rub", "sort_order", "title"],
    );
    expect(JSON.parse(String(init?.body)).price_rub).toBe(50);
  });

  it("удаление спрашивает подтверждение и говорит, что заказы останутся", async () => {
    const { Products } = await import("@/features/admin/Products");
    const fn = vi.fn(async (_url: string, _init?: RequestInit) => new Response(JSON.stringify({ deleted: true }), { status: 200 }));
    vi.stubGlobal("fetch", withStudio(fn));
    const onChanged = vi.fn(async () => {});
    render(
      <Products products={[product()]} layout={testLayout} onChanged={onChanged} onCreate={() => {}} onVariant={() => {}} />,
    );
    fireEvent.click(screen.getByRole("button", { name: /Под дождём/ }));
    fireEvent.click(screen.getByRole("button", { name: "Удалить" }));
    const confirm = screen.getByRole("group", { name: "Удалить «Под дождём»?" });
    expect(confirm).toHaveTextContent("Заказы по нему (2) и их ролики останутся");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(fn).not.toHaveBeenCalled();
    fireEvent.click(within(confirm).getByRole("button", { name: "Удалить насовсем" }));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(fn.mock.calls[0]).toEqual(["/api/admin/products/7", expect.objectContaining({ method: "DELETE" })]);
  });

  it("категории открываются страницей, не окном", async () => {
    const { Products } = await import("@/features/admin/Products");
    vi.stubGlobal("fetch", withStudio(async () => new Response("{}", { status: 200 })));
    render(
      <Products products={[product()]} layout={testLayout} onChanged={async () => {}} onCreate={() => {}} onVariant={() => {}} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Категории" }));
    expect(screen.getByRole("heading", { name: "Категории витрины" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Назад" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Назад" }));
    expect(screen.queryByRole("heading", { name: "Категории витрины" })).not.toBeInTheDocument();
  });

  it("упавшую генерацию можно удалить с подтверждением на странице", async () => {
    const { Products } = await import("@/features/admin/Products");
    const failed = {
      id: "r1", template_id: 3, product_id: null, title: "Кино-нуар", prompt: "film noir",
      duration_s: 10, resolution: "720p", provider: "routerai", model: "test/model",
      status: "failed", cost_rub: 0, error: "rejected:bad",
      created_at: "2026-11-22T12:00:00Z", finished_at: null, video_ready: false, frame_ready: false,
    };
    const fn = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/admin/studio/runs/r1" && init?.method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      return new Response("{}", { status: 200 });
    });
    vi.stubGlobal("fetch", withStudio(fn, [failed]));
    const onChanged = vi.fn(async () => {});
    render(
      <Products products={[]} layout={testLayout} onChanged={onChanged} onCreate={() => {}} onVariant={() => {}} />,
    );
    fireEvent.click(await screen.findByRole("button", { name: /Открыть генерацию Кино-нуар/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Удалить" }));
    fireEvent.click(screen.getByRole("button", { name: "Удалить насовсем" }));
    await waitFor(() => expect(fn.mock.calls.some(([url, init]) => url === "/api/admin/studio/runs/r1" && init?.method === "DELETE")).toBe(true));
  });

  it("«Новый вариант» собирает шаблон из настроек видео и открывает его в «Шаблонах»", async () => {
    const { Products } = await import("@/features/admin/Products");
    vi.stubGlobal("fetch", withStudio(async () => new Response(JSON.stringify({ id: 42 }), { status: 201 })));
    const onVariant = vi.fn();
    render(
      <Products products={[product()]} layout={testLayout} onChanged={async () => {}} onCreate={() => {}} onVariant={onVariant} />,
    );
    fireEvent.click(screen.getByRole("button", { name: /Под дождём/ }));
    fireEvent.click(screen.getByRole("button", { name: "Новый вариант" }));
    await waitFor(() => expect(onVariant).toHaveBeenCalledWith(42));
  });

  it("у фото и видео есть обычное скачивание, скачивание с баннером и копирование ссылки на товар", async () => {
    const { Products } = await import("@/features/admin/Products");
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    vi.stubGlobal("fetch", withStudio(async () => new Response("{}", { status: 200 })));
    const empty = { onChanged: async () => {}, onCreate: () => {}, onVariant: () => {} };

    const videoView = render(<Products products={[product()]} layout={testLayout} {...empty} />);
    fireEvent.click(screen.getByRole("button", { name: /Под дождём/ }));
    expect(screen.getByRole("link", { name: "Скачать видео" })).toHaveAttribute(
      "href",
      "/api/admin/products/7/example?download=true",
    );
    expect(screen.getByRole("button", { name: "Скачать с баннером" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Карусель для публикации" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Скопировать ссылку" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/s/rain`));
    expect(await screen.findByRole("status")).toHaveTextContent("Ссылка скопирована");
    videoView.unmount();

    const photo = product({
      id: 8,
      slug: "portret",
      title: "Портрет",
      generation: { kind: "photo", model: "test/model", resolution: "1k", image_mode: "references", audio: false },
      example_url: "/api/admin/products/8/example",
    });
    render(<Products products={[photo]} layout={testLayout} {...empty} />);
    fireEvent.click(screen.getByRole("button", { name: /Портрет/ }));
    expect(screen.getByRole("link", { name: "Скачать фото" })).toHaveAttribute(
      "href",
      "/api/admin/products/8/example?download=true",
    );
    expect(screen.getByRole("button", { name: "Скачать с баннером" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Скопировать ссылку" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/s/portret`));
  });

  it("у фототовара карусель скачивается кадрами, без архива", async () => {
    const { Products } = await import("@/features/admin/Products");
    const slides = [1, 2, 3, 4, 5].map((index) => ({
      index,
      url: `/api/admin/products/8/carousel/${index}`,
      download_url: `/api/admin/products/8/carousel/${index}?download=true`,
    }));
    const fn = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/admin/products/8/carousel" && init?.method === "POST") {
        return new Response(JSON.stringify({ slides }), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    });
    vi.stubGlobal("fetch", withStudio(fn));
    const photo = product({
      id: 8,
      slug: "portret",
      title: "Портрет",
      generation: { kind: "photo", model: "test/model", resolution: "1k", image_mode: "references", audio: false },
      example_url: "/api/admin/products/8/example",
    });
    render(
      <Products
        products={[photo]}
        layout={testLayout}
        onChanged={async () => {}}
        onCreate={() => {}}
        onVariant={() => {}}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /Портрет/ }));
    fireEvent.click(screen.getByRole("button", { name: "Карусель для публикации" }));
    expect(await screen.findByRole("button", { name: "Скачать все" })).toBeInTheDocument();
    for (const index of [1, 2, 3, 4, 5]) {
      expect(screen.getByRole("link", { name: `Скачать ${index}` })).toHaveAttribute(
        "href",
        `/api/admin/products/8/carousel/${index}?download=true`,
      );
    }
    expect(fn.mock.calls.some(([url, init]) => url === "/api/admin/products/8/carousel" && init?.method === "POST")).toBe(
      true,
    );
    expect(screen.queryByRole("link", { name: /архив|zip/i })).toBeNull();
  });
});

it("идущая генерация сразу видна в «Видео» жёлтой «Генерацией», упавшая старая попытка скрыта новой", async () => {
  const { Products } = await import("@/features/admin/Products");
  const run = (over: Record<string, unknown>) => ({
    id: "r", template_id: 5, product_id: null, title: "Снег", prompt: "snow", duration_s: 10, resolution: "720p",
    provider: "routerai", model: "test/model", status: "running", cost_rub: 0, error: null,
    created_at: "2026-11-25T10:00:00Z", finished_at: null, video_ready: false, frame_ready: false, ...over,
  });
  vi.stubGlobal(
    "fetch",
    withStudio(async () => new Response("{}"), [
      run({ id: "old", status: "failed", error: "x", created_at: "2026-11-25T09:00:00Z" }),
      run({ id: "new" }),
      run({ id: "done", template_id: 9, product_id: 7, status: "succeeded", cost_rub: 42.5, model: "test/model" }),
    ]),
  );
  const onVariant = vi.fn();
  render(<Products products={[product()]} layout={testLayout} onChanged={async () => {}} onCreate={() => {}} onVariant={onVariant} />);
  const row = await screen.findByRole("button", { name: /Открыть генерацию Снег/ });
  expect(row).toHaveTextContent("Генерация");
  expect(screen.getAllByRole("button", { name: /Открыть генерацию/ })).toHaveLength(1);
  vi.stubGlobal("fetch", withStudio(async () => new Response(JSON.stringify({ id: 42 }), { status: 201 })));
  const tpl = screen.getByRole("button", { name: /Открыть видео Под дождём/ });
  expect(tpl).toHaveTextContent("Выключен");
  expect(tpl).toHaveTextContent("42,50 ₽");
  fireEvent.click(tpl);
  expect(screen.getByText("Расход на генерацию").nextSibling).toHaveTextContent("42,50 ₽");
  fireEvent.click(screen.getByRole("button", { name: "Новый вариант" }));
  await waitFor(() => expect(onVariant).toHaveBeenCalledWith(42));
  expect(screen.getByRole("button", { name: "Скачать с баннером" })).toBeInTheDocument();
});

it("содержит семь разделов и открывает таблицу пользователей", async () => {
  mockFetch({
    "/api/admin/me": { status: 200, body: { admin: true } },
    "/api/admin/products": { status: 200, body: [] },
    "/api/admin/users?search=&limit=50&offset=0": {
      status: 200,
      body: {
        items: [
          {
            id: "u1",
            email: "buyer@example.com",
            created_at: "2026-11-23T10:00:00Z",
            orders: 2,
          },
        ],
        total: 1,
        limit: 50,
        offset: 0,
      },
    },
  });
  render(<AdminView />);
  const nav = await screen.findByRole("navigation", {
    name: "Разделы админки",
  });
  expect(nav.querySelectorAll("button")).toHaveLength(7);
  fireEvent.click(screen.getByRole("button", { name: "Пользователи" }));
  expect((await screen.findAllByText("buyer@example.com")).length).toBeGreaterThan(0);
  expect(
    screen.getByRole("columnheader", { name: "Регистрация" }),
  ).toBeInTheDocument();
  expect(screen.getAllByText(/23\.11\.2026.*13:00 МСК/).length).toBeGreaterThan(0);
  // Деталь пользователя открывается на месте списка, сверху — «Назад».
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }), { status: 200 })),
  );
  fireEvent.click(screen.getAllByRole("button", { name: "Открыть buyer@example.com" })[0]!);
  expect(await screen.findByRole("heading", { name: "buyer@example.com" })).toBeInTheDocument();
  expect(screen.getAllByText("Заказов нет.").length).toBeGreaterThan(0);
  fireEvent.click(screen.getByRole("button", { name: "Назад" }));
  expect((await screen.findAllByText("buyer@example.com")).length).toBeGreaterThan(0);
});

it("puts the current heading and real filters in the top bar, logout in the sidebar, and focuses section changes", async () => {
  mockFetch({
    "/api/admin/me": { status: 200, body: { admin: true } },
    "/api/admin/products": { status: 200, body: [] },
    "/api/admin/users?search=&limit=50&offset=0": { status: 200, body: { items: [], total: 0, limit: 50, offset: 0 } },
    "/api/admin/generations?search=&status=&limit=20&offset=0": { status: 200, body: { items: [], total: 0, limit: 20, offset: 0 } },
    "/api/admin/payments?search=&status=&limit=50&offset=0": { status: 200, body: { items: [], total: 0, limit: 50, offset: 0 } },
  });
  render(<AdminView />);
  const header = await screen.findByRole("banner", { name: "Панель действий" });
  expect(within(header).getByRole("heading", { level: 1, name: "Посещения" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Выйти" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /На сайт/ })).not.toBeInTheDocument();
  expect(within(header).queryByRole("searchbox")).not.toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Админка" })).not.toBeInTheDocument();
  const nav = screen.getByRole("navigation", { name: "Разделы админки" });
  expect(within(nav).getAllByRole("button")).toHaveLength(7);
  fireEvent.click(within(nav).getByRole("button", { name: "Пользователи" }));
  await waitFor(() => expect(screen.getByRole("heading", { level: 1, name: "Пользователи" })).toHaveFocus());
  expect(within(screen.getByRole("banner")).getByLabelText("Поиск по почте")).toBeInTheDocument();
  expect(within(screen.getByRole("main")).queryByRole("searchbox")).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "К содержимому" })).toHaveAttribute("href", "#admin-content");
  fireEvent.click(within(screen.getByRole("navigation", { name: "Разделы админки" })).getByRole("button", { name: "Платежи" }));
  await waitFor(() => expect(screen.getByRole("heading", { level: 1, name: "Платежи" })).toHaveFocus());
  expect(within(screen.getByRole("banner")).getByLabelText("Статус оплаты")).toBeInTheDocument();
  fireEvent.click(within(screen.getByRole("navigation", { name: "Разделы админки" })).getByRole("button", { name: "Шаблоны" }));
  await waitFor(() => expect(screen.getByRole("heading", { level: 1, name: "Шаблоны" })).toHaveFocus());
  expect(within(screen.getByRole("banner")).queryByRole("searchbox")).not.toBeInTheDocument();
});

it("filters the entire templates catalogue by title/status and resets without hiding late entries", async () => {
  const cards = Array.from({ length: 207 }, (_, index) =>
    product({ id: index + 1, slug: `product-${index}`, title: index === 206 ? "Последний шаблон" : `Шаблон ${index}`, sort_order: index, is_active: index === 206, orders: 0 }),
  );
  mockFetch({
    "/api/admin/me": { status: 200, body: { admin: true } },
    "/api/admin/products": { status: 200, body: cards },
  });
  render(<AdminView />);
  fireEvent.click(await screen.findByRole("button", { name: "Видео" }));
  const header = screen.getByRole("banner");
  const search = within(header).getByLabelText("Поиск по названию");
  const status = within(header).getByLabelText("Статус");
  const pick = (name: string) => {
    fireEvent.click(status);
    fireEvent.click(screen.getByRole("option", { name }));
  };
  fireEvent.change(search, { target: { value: "ПОСЛЕДНИЙ" } });
  expect(await screen.findByRole("button", { name: /Последний шаблон/ })).toBeInTheDocument();
  pick("Выключен");
  expect(screen.getByText("Ничего не найдено.")).toBeInTheDocument();
  pick("Активен");
  expect(screen.getByRole("button", { name: /Последний шаблон/ })).toHaveTextContent("Активен");
  fireEvent.change(search, { target: { value: "" } });
  pick("Выключен");
  expect(screen.getByText(/1–20 из 206/)).toBeInTheDocument();
  fireEvent.change(search, { target: { value: "Шаблон 205" } });
  expect(screen.getByRole("button", { name: /Шаблон 205/ })).toBeInTheDocument();
  fireEvent.change(search, { target: { value: "" } });
  pick("Все статусы");
  expect(screen.getByText("207 из 207")).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Категории витрины" })).not.toBeInTheDocument();
});

it("история генераций — таблица, а ролик, скачивание и фото открываются карточкой", async () => {
  const row = {
    id: "order-1",
    created_at: "2026-11-23T10:00:00Z",
    email: "buyer@example.com",
    template: "Кино-нуар",
    amount_kopecks: 25000,
    kind: "video",
    status: "succeeded",
    order_status: "fulfilled",
    video_ready: true,
  };
  mockFetch({
    "/api/admin/me": { status: 200, body: { admin: true } },
    "/api/admin/products": { status: 200, body: [] },
    "/api/admin/generations?search=&status=&limit=20&offset=0": {
      status: 200,
      body: { items: [row], total: 1, limit: 20, offset: 0 },
    },
    "/api/admin/orders/order-1": {
      status: 200,
      body: {
        ...row,
        prompt: "ночной город",
        cost_kopecks: 1200,
        error: null,
        photos: [{ position: 0, label: "Герой" }],
      },
    },
  });
  render(<AdminView />);
  fireEvent.click(await screen.findByRole("button", { name: "Генерации" }));
  expect(await screen.findByRole("columnheader", { name: "Покупатель" })).toBeInTheDocument();
  expect(screen.getByRole("columnheader", { name: "Товар" })).toBeInTheDocument();
  expect(document.querySelector("video")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Открыть генерацию Кино-нуар" }));
  expect(await screen.findByRole("heading", { name: "Кино-нуар" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Скачать видео" })).toHaveAttribute(
    "href",
    "/api/admin/orders/order-1/video?download=true",
  );
  expect(screen.getByText("ночной город")).toBeInTheDocument();
  expect(screen.getByRole("img", { name: "Герой" })).toHaveAttribute("src", "/api/admin/orders/order-1/photos/0");
  expect(screen.queryByText("order-1")).not.toBeInTheDocument();
});

const SUMMARY = {
  users: 0,
  payments_succeeded: 0,
  revenue_kopecks: 0,
  refunds_kopecks: 0,
  fulfilled: 0,
  processing: 0,
  failed: 0,
  needs_review: 0,
  customer_generation_cost_kopecks: 0,
  example_generation_cost_kopecks: 0,
  order_videos_without_reported_cost: 0,
  examples_without_reported_cost: 0,
};

function nalogBody(overrides: Partial<{
  configured: boolean;
  formation: { ready: boolean; missing: string[] };
  delivery: { ready: boolean; missing: string[] };
}> = {}) {
  return {
    configured: false,
    status: "not_configured",
    inn_masked: null,
    token_expire_in: null,
    formation: { ready: false, missing: ["NPD_INN", "NPD_PASSWORD"] },
    delivery: { ready: false, missing: ["SMTP_USER", "SMTP_PASSWORD"] },
    ...overrides,
  };
}

it("показывает красное предупреждение о чеках только в разделе «Платежи»", async () => {
  mockFetch({
    "/api/admin/me": { status: 200, body: { admin: true } },
    "/api/admin/products": { status: 200, body: [] },
    "/api/admin/summary": { status: 200, body: SUMMARY },
    "/api/admin/nalog": { status: 200, body: nalogBody() },
    "/api/admin/payments?search=&status=&limit=50&offset=0": {
      status: 200,
      body: { items: [], total: 0, limit: 50, offset: 0 },
    },
  });
  render(<AdminView />);
  expect(await screen.findByRole("heading", { name: "Посещения" })).toBeInTheDocument();
  expect(screen.queryByText(/Формирование чеков недоступно/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Платежи" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("NPD_INN и NPD_PASSWORD");
  expect(alert).toHaveTextContent("чеки в «Моём налоге» не формируются");
  expect(alert).toHaveTextContent("SMTP_USER и SMTP_PASSWORD");
  expect(alert).toHaveTextContent("Письма со ссылкой на чек не отправляются");
  expect(alert).not.toHaveTextContent("lkfl-password");
});

it("различает частичные настройки: только отсутствие пароля налоговой или только SMTP", async () => {
  mockFetch({
    "/api/admin/me": { status: 200, body: { admin: true } },
    "/api/admin/products": { status: 200, body: [] },
    "/api/admin/summary": { status: 200, body: SUMMARY },
    "/api/admin/nalog": {
      status: 200,
      body: nalogBody({
        formation: { ready: false, missing: ["NPD_PASSWORD"] },
        delivery: { ready: true, missing: [] },
      }),
    },
    "/api/admin/payments?search=&status=&limit=50&offset=0": { status: 200, body: { items: [], total: 0, limit: 50, offset: 0 } },
  });
  render(<AdminView />);
  fireEvent.click(await screen.findByRole("button", { name: "Платежи" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("NPD_PASSWORD");
  expect(alert).not.toHaveTextContent("NPD_INN и");
  expect(alert).not.toHaveTextContent("SMTP_USER");
});

it("скрывает предупреждение, когда формирование и отправка чеков настроены", async () => {
  mockFetch({
    "/api/admin/me": { status: 200, body: { admin: true } },
    "/api/admin/products": { status: 200, body: [] },
    "/api/admin/summary": { status: 200, body: SUMMARY },
    "/api/admin/nalog": {
      status: 200,
      body: nalogBody({
        configured: true,
        formation: { ready: true, missing: [] },
        delivery: { ready: true, missing: [] },
      }),
    },
  });
  render(<AdminView />);
  expect(await screen.findByRole("heading", { name: "Посещения" })).toBeInTheDocument();
  expect(screen.queryByText(/Формирование чеков недоступно/)).not.toBeInTheDocument();
  expect(screen.queryByText(/Отправка ссылок на чеки недоступна/)).not.toBeInTheDocument();
});
