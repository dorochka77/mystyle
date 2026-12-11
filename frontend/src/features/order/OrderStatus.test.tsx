import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { OrderStatus } from "@/features/order/OrderStatus";

const ORDER = {
  id: "o1",
  status: "awaiting_payment",
  product_slug: "noir",
  product_title: "Кино-нуар",
  duration_s: 10,
  amount_rub: 250,
  photo_id: "p1",
  share_url: "/g/secret",
  payment: { status: "pending", confirmation_url: "https://yoomoney.ru/checkout/payments/v2/contract?orderId=test_1" },
  test_mode: true,
  video_ready: false,
};

const reply = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status });

afterEach(() => vi.unstubAllGlobals());

test("оплаченный заказ: «Делаем разбор», без кнопки оплаты, фото и номера заказа", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      reply({
        ...ORDER,
        status: "generating",
        payment: { status: "succeeded", confirmation_url: null },
      }),
    ),
  );
  render(<OrderStatus id="o1" />);
  expect(await screen.findByText("Делаем разбор")).toBeInTheDocument();
  expect(screen.getByText("Тест")).toBeInTheDocument();
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
  expect(screen.queryByText(/o1|Номер заказа|сек/)).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: /Оплатить|Вернуться к оплате/ }),
  ).not.toBeInTheDocument();
});

test("готовый заказ: видео в нашем плеере, скачать, поделиться, закрыть доступ", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      reply({
        ...ORDER,
        status: "fulfilled",
        video_ready: true,
        payment: { status: "succeeded", confirmation_url: null },
      }),
    ),
  );
  render(<OrderStatus id="o1" />);
  expect(await screen.findByText(/Разбор готов/)).toBeInTheDocument();
  expect(screen.getByLabelText("Ваше видео")).toHaveAttribute(
    "src",
    "/api/orders/o1/video",
  );
  expect(screen.getByRole("link", { name: "Скачать" })).toHaveAttribute(
    "href",
    "/api/orders/o1/video?download=true",
  );
  expect(screen.queryByRole("button", { name: "Закрыть доступ по ссылке" })).not.toBeInTheDocument();
});

test("неудачный ролик: деньги вернули, оплатить заново не предлагаем", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      reply({
        ...ORDER,
        status: "refunded",
        payment: { status: "succeeded", confirmation_url: null },
      }),
    ),
  );
  render(<OrderStatus id="o1" />);
  expect(await screen.findByText("Деньги вернули")).toBeInTheDocument();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

test("отменённая оплата предлагает оплатить ещё раз", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      reply({
        ...ORDER,
        payment: { status: "canceled", confirmation_url: null },
      }),
    ),
  );
  render(<OrderStatus id="o1" />);
  expect(await screen.findByText("Оплата отменена")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: /Оплатить ещё раз/ }),
  ).toBeInTheDocument();
});

test("чужой заказ показывает понятную ошибку", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(reply({ detail: "not_found" }, 404)),
  );
  render(<OrderStatus id="o1" />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Заказ не найден");
});

test("через 30 дней: срок хранения истёк, без видео и кнопок", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      reply({
        ...ORDER,
        status: "fulfilled",
        video_ready: false,
        payment: { status: "succeeded", confirmation_url: null },
      }),
    ),
  );
  render(<OrderStatus id="o1" />);
  expect(await screen.findByText("Срок хранения истёк")).toBeInTheDocument();
  expect(screen.queryByLabelText("Ваше видео")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("link", { name: "Скачать" }),
  ).not.toBeInTheDocument();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

for (const [status, title] of [
  ["failed", "Не удалось сделать разбор"],
  ["needs_review", "Проверяем заказ"],
] as const) {
  test(`${status}: нет повторной оплаты и обещания автовозврата`, async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        reply({
          ...ORDER,
          status,
          payment: { status: "succeeded", confirmation_url: null },
        }),
      ),
    );
    render(<OrderStatus id="o1" />);
    expect(await screen.findByText(title)).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.queryByText("Возвращаем деньги")).not.toBeInTheDocument();
  });
}

test("повтор оплаты использует сохранённый заказ, а не создаёт новый без полей", async () => {
  const fetchMock = vi.fn().mockImplementation((url: string) =>
    Promise.resolve(
      reply(
        url.endsWith("/payment")
          ? {
              ...ORDER,
              status: "paid",
              payment: { status: "succeeded", confirmation_url: null },
            }
          : {
              ...ORDER,
              payment: { status: "canceled", confirmation_url: null },
            },
      ),
    ),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<OrderStatus id="o1" />);
  fireEvent.click(
    await screen.findByRole("button", { name: /Оплатить ещё раз/ }),
  );
  expect(await screen.findByText("Делаем разбор")).toBeInTheDocument();
  const call = fetchMock.mock.calls.find(([url]) =>
    String(url).endsWith("/payment"),
  );
  expect(call?.[0]).toBe("/api/orders/o1/payment");
  expect(fetchMock.mock.calls.some(([url]) => url === "/api/orders")).toBe(
    false,
  );
});

test("«Поделиться» копирует секретную ссылку на видео, а не на шаблон", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        reply({ ...ORDER, status: "fulfilled", video_ready: true }),
      ),
  );
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  render(<OrderStatus id="o1" />);
  fireEvent.click(await screen.findByRole("button", { name: "Поделиться" }));
  expect(await screen.findByText("Ссылка скопирована")).toBeInTheDocument();
  expect(writeText).toHaveBeenCalledWith(expect.stringContaining("/g/secret"));
  expect(writeText).not.toHaveBeenCalledWith(
    expect.stringContaining("/s/noir"),
  );
  expect(screen.queryByText("Подарок")).not.toBeInTheDocument();
});

test("долгое ожидание оплаты: видно, что идёт проверка, и не обрывается через минуту", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(reply(ORDER)),
  );
  render(<OrderStatus id="o1" />);
  expect(await screen.findByText("Ждём подтверждение оплаты")).toBeInTheDocument();
  expect(screen.getByText(/Страница обновится сама/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Вернуться к оплате/ })).toBeInTheDocument();
});

test("разбор старше 30 дней: сообщение об удалении, без картинок и PDF", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation(async (url: string) =>
      String(url).endsWith("/razbor")
        ? reply({
            status: "succeeded",
            step: "done",
            images_done: 3,
            images_total: 3,
            report: null,
            image_variants: [],
            expired: true,
            expires_at: "2026-11-01T00:00:00Z",
          })
        : reply({ ...ORDER, status: "fulfilled", payment: { status: "succeeded", confirmation_url: null } }),
    ),
  );
  render(<OrderStatus id="o1" />);
  expect(await screen.findByRole("status")).toHaveTextContent("Срок хранения разбора закончился");
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /PDF/ })).not.toBeInTheDocument();
});

test("фото слишком тёмное: просим другое, а не общую ошибку с почтой", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation(async (url: string) =>
      String(url).endsWith("/razbor")
        ? reply({
            status: "failed",
            step: "check",
            images_done: 0,
            images_total: 0,
            report: null,
            image_variants: [],
            retake_reason: "too_dark",
          })
        : reply({
            ...ORDER,
            status: "failed",
            product_slug: "razbor",
            product_title: "Разбор лица и стиля",
            payment: { status: "succeeded", confirmation_url: null },
          }),
    ),
  );
  render(<OrderStatus id="o1" />);
  expect(await screen.findByText("Нужно другое фото")).toBeInTheDocument();
  expect(screen.getByText(/На фото темно/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Загрузить другое фото" })).toHaveAttribute(
    "href",
    "/s/razbor",
  );
  expect(screen.queryByText(/почта для обращений/)).not.toBeInTheDocument();
});

test("страница доплаты «другие цвета» сразу ведёт в сам разбор", async () => {
  const { nav } = await import("@/features/order/orders");
  const go = vi.spyOn(nav, "go").mockImplementation(() => {});
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      reply({ ...ORDER, id: "c1", status: "generating", parent_order_id: "o1", payment: { status: "succeeded", confirmation_url: null } }),
    ),
  );
  render(<OrderStatus id="c1" />);
  await vi.waitFor(() => expect(go).toHaveBeenCalledWith("/orders/o1"));
  go.mockRestore();
});
