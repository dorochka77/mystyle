import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { nav } from "@/features/order/orders";
import { ProductFlow } from "@/features/order/ProductFlow";

const PRODUCT = {
  slug: "noir",
  title: "Кино-нуар",
  description: "",
  duration_s: 12,
  price_rub: 250,
  poster_url: "/api/products/x/poster", example_url: "/api/products/x/example", preview_url: "/api/products/x/preview",
  category_slug: "memories",
  category_name: "Воспоминания",
  category_sort_order: 1,
  fields: [
    {
      type: "photo" as const,
      key: "photo",
      label: "Фото",
      count: 1,
      required: true,
    },
  ],
};
const PHOTO = {
  id: "abc",
  status: "checked",
  width: 900,
  height: 1200,
  crop: { x: 112, y: 0, w: 675, h: 1200 },
};

const file = (name: string, type: string, size = 1000) =>
  new File([new Uint8Array(size)], name, { type });
const pick = (f: File) =>
  fireEvent.change(screen.getByLabelText("Выбрать фото"), {
    target: { files: [f] },
  });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.sessionStorage.clear();
});

type Reply = { status: number; body: unknown };
/** Подменяет fetch: ответ выбирается по «МЕТОД путь», очереди отвечают по порядку. */
function server(routes: Record<string, Reply | Reply[]>) {
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${url}`;
    const r = routes[key];
    const reply = Array.isArray(r) ? r.shift() : r;
    if (!reply) throw new Error(`нет ответа для ${key}`);
    return new Response(JSON.stringify(reply.body), { status: reply.status });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}
const ME = { status: 200, body: { email: "me@example.com" } };
const ANON = { status: 401, body: { detail: "login_required" } };
const UPLOAD = { status: 201, body: PHOTO };
// Загрузка фото: форма от API, файл прямо в S3, подтверждение в API.
const UPLOAD_OK = {
  "POST /api/photos/uploads": {
    status: 201,
    body: {
      upload_id: "u1",
      url: "https://s3.test/b",
      fields: { key: "uploads/u1" },
    },
  },
  "POST https://s3.test/b": { status: 200, body: {} },
  "POST /api/photos": UPLOAD,
};
const ORDER = {
  status: 201,
  body: {
    id: "o1",
    status: "awaiting_payment",
    payment: { status: "pending", confirmation_url: "https://yoomoney.ru/checkout/payments/v2/contract?orderId=test_1" },
  },
};

async function toPayment() {
  render(<ProductFlow product={PRODUCT} />);
  pick(file("me.jpg", "image/jpeg"));
  await vi.waitFor(() =>
    expect(screen.getByRole("button", { name: "Продолжить" })).toBeEnabled(),
  );
  fireEvent.click(screen.getByRole("button", { name: "Продолжить" }));
  await screen.findByText("Шаг 2 из 2");
}

test("шаг 1: просит фото, оплата закрыта, выбора длительности нет", () => {
  render(<ProductFlow product={PRODUCT} />);
  expect(
    screen.getByRole("heading", { name: "Кино-нуар" }),
  ).toBeInTheDocument();
  expect(screen.getByLabelText("Выбрать фото")).toBeInTheDocument();
  expect(screen.getByText("Шаг 1 из 2")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Шаг 2" })).toBeDisabled();
  expect(screen.queryByRole("radiogroup")).toBeNull();
});

test("после заполнения переход к оплате: секунд и цены в тексте нет, цена только на кнопке", async () => {
  server({ ...UPLOAD_OK, "GET /api/auth/me": ME });
  await toPayment();

  expect(screen.queryByText(/12 сек/)).not.toBeInTheDocument();
  expect(screen.queryByText("Это подарок")).not.toBeInTheDocument();
  await vi.waitFor(() =>
    expect(screen.getByRole("button", { name: /Оплатить/ })).toBeEnabled(),
  );
  expect(screen.getByRole("button", { name: /Оплатить/ })).toHaveTextContent(
    "250 ₽",
  );
  expect(screen.getByText("me@example.com")).toBeInTheDocument();

  // Фото не подменяет пример: видео остаётся на экране, фото — миниатюрой в шаге.
  expect(screen.getByLabelText("Пример видео")).toHaveAttribute("src", "/api/products/x/example");
  expect(screen.queryByAltText("Ваше исходное фото")).not.toBeInTheDocument();
  expect(screen.getByAltText("Ваш кадр")).toHaveClass("h-11");
});

test("ошибка загрузки остаётся на шаге 1 и понятна", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "photo_invalid" }), {
        status: 422,
      }),
    ),
  );
  render(<ProductFlow product={PRODUCT} />);
  pick(file("group.jpg", "image/jpeg"));
  expect(await screen.findByRole("alert")).toHaveTextContent("фото");
  expect(screen.getByLabelText("Выбрать фото")).toBeInTheDocument();
});

test("неподходящий формат отсекается ещё до отправки", () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  render(<ProductFlow product={PRODUCT} />);
  pick(file("anim.gif", "image/gif"));
  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(fetchMock).not.toHaveBeenCalled();
});

test("кнопка «Оплатить» создаёт заказ и ведёт на страницу оплаты", async () => {
  const go = vi.spyOn(nav, "go").mockImplementation(() => {});
  document.cookie = "vg_csrf=tok123";
  const fetchMock = server({
    ...UPLOAD_OK,
    "GET /api/auth/me": ME,
    "POST /api/orders": ORDER,
  });
  await toPayment();
  const payBtn = screen.getByRole("button", { name: /Оплатить/ });
  await vi.waitFor(() => expect(payBtn).toBeEnabled());
  fireEvent.click(payBtn);

  await vi.waitFor(() => expect(go).toHaveBeenCalledWith("https://yoomoney.ru/checkout/payments/v2/contract?orderId=test_1"));
  const call = fetchMock.mock.calls.find((c) => c[0] === "/api/orders");
  const init = call?.[1] as RequestInit;
  expect(JSON.parse(init.body as string)).toEqual({
    photo_inputs: { photo: ["abc"] },
    product_slug: "noir",
  });
  expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe(
    "tok123",
  );
  document.cookie = "vg_csrf=; max-age=0";
  go.mockRestore();
});

test("если платёжка не ответила, показывает ошибку и даёт нажать ещё раз", async () => {
  server({
    ...UPLOAD_OK,
    "GET /api/auth/me": ME,
    "POST /api/orders": {
      status: 503,
      body: { detail: "payment_unavailable" },
    },
  });
  await toPayment();
  const payBtn = screen.getByRole("button", { name: /Оплатить/ });
  await vi.waitFor(() => expect(payBtn).toBeEnabled());
  fireEvent.click(payBtn);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "второй платёж не создастся",
  );
  expect(screen.getByRole("button", { name: /Оплатить/ })).toBeEnabled();
});

test("без входа на шаге оплаты просит почту и код, фото остаётся", async () => {
  const fetchMock = server({
    ...UPLOAD_OK,
    "GET /api/auth/me": ANON,
    "POST /api/auth/request": { status: 200, body: { resend_after_s: 60 } },
    "POST /api/auth/verify": [
      { status: 400, body: { detail: "code_invalid" } },
      ME,
    ],
  });
  await toPayment();
  const emailInput = await screen.findByLabelText("Почта");
  expect(screen.queryByRole("button", { name: /Оплатить/ })).toBeNull();

  const send = screen.getByRole("button", { name: /Получить код/ });
  fireEvent.change(emailInput, { target: { value: "me@example.com" } });
  expect(send).toBeDisabled(); // без галочек код не отправить
  fireEvent.click(screen.getByRole("checkbox", { name: /политику/ }));
  expect(send).toBeDisabled(); // одной галочки мало
  fireEvent.click(screen.getByRole("checkbox", { name: /согласие/ }));
  expect(screen.getByRole("link", { name: /согласие/ })).toHaveAttribute(
    "href",
    "/consent",
  );
  expect(screen.getByRole("link", { name: /политику/ })).toHaveAttribute(
    "href",
    "/privacy",
  );
  fireEvent.change(emailInput, { target: { value: "bad" } });
  fireEvent.click(send);
  expect(screen.getByRole("alert")).toHaveTextContent("Проверьте адрес");

  fireEvent.change(emailInput, { target: { value: " me@example.com " } });
  fireEvent.click(screen.getByRole("button", { name: /Получить код/ }));
  const codeInput = await screen.findByLabelText("Код из письма");
  expect(
    screen.getByRole("button", { name: /Новый код через 60/ }),
  ).toBeDisabled();

  fireEvent.change(codeInput, { target: { value: "12-34-56" } });
  expect(await screen.findByRole("alert")).toHaveTextContent("Код не подходит");
  fireEvent.change(codeInput, { target: { value: "654321" } });

  const payBtn = await screen.findByRole("button", { name: /Оплатить/ });
  await vi.waitFor(() => expect(payBtn).toBeEnabled());
  expect(screen.getByAltText("Ваш кадр")).toBeInTheDocument();
  const bodies = fetchMock.mock.calls
    .filter((c) => c[0] === "/api/auth/verify")
    .map((c) => JSON.parse((c[1] as RequestInit).body as string));
  expect(bodies).toEqual([
    {
      email: "me@example.com",
      code: "123456",
      privacy: true,
      pd_consent: true,
    },
    {
      email: "me@example.com",
      code: "654321",
      privacy: true,
      pd_consent: true,
    },
  ]);
});

const GENERIC_PRODUCT = {
  ...PRODUCT,
  fields: [
    ...PRODUCT.fields,
    {
      type: "date" as const,
      key: "date",
      label: "Дата события",
      min_date: "2020-01-01",
      max_date: "2030-12-31",
    },
    {
      type: "text" as const,
      key: "speech",
      label: "Реплика",
      max_len: 100,
      default: "Добрый вечер!",
      multiline: true,
    },
  ],
};

test("динамическая форма: дата, значение по умолчанию и редактируемая реплика", async () => {
  const go = vi.spyOn(nav, "go").mockImplementation(() => {});
  const fetchMock = server({
    ...UPLOAD_OK,
    "GET /api/auth/me": ME,
    "POST /api/orders": ORDER,
  });
  render(<ProductFlow product={GENERIC_PRODUCT} />);
  pick(file("me.jpg", "image/jpeg"));
  await screen.findByRole("button", { name: "Продолжить" });
  const proceed = () => screen.getByRole("button", { name: "Продолжить" });
  expect(proceed()).toBeDisabled();
  expect(screen.getByLabelText("Реплика")).toHaveValue("Добрый вечер!");
  fireEvent.change(screen.getByLabelText("Дата события"), {
    target: { value: "2026-08-01" },
  });
  await vi.waitFor(() => expect(proceed()).toBeEnabled());
  fireEvent.change(screen.getByLabelText("Реплика"), { target: { value: "" } });
  expect(proceed()).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Реплика"), {
    target: { value: "Оля, с днём рождения!" },
  });
  expect(screen.getByText("21 / 100")).toBeInTheDocument();
  fireEvent.click(proceed());
  await screen.findByText("me@example.com");
  fireEvent.click(screen.getByRole("button", { name: /Оплатить/ }));
  await vi.waitFor(() =>
    expect(fetchMock.mock.calls.some(([url]) => url === "/api/orders")).toBe(
      true,
    ),
  );
  const call = fetchMock.mock.calls.find(([url]) => url === "/api/orders");
  expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({
    inputs: { date: "2026-08-01", speech: "Оля, с днём рождения!" },
  });
  await vi.waitFor(() => expect(go).toHaveBeenCalled());
  go.mockRestore();
});

test("оформление не содержит промокодов и передаёт только данные покупки", async () => {
  const go = vi.spyOn(nav, "go").mockImplementation(() => {});
  const fn = server({
    ...UPLOAD_OK,
    "GET /api/auth/me": ME,
    "POST /api/orders": ORDER,
  });
  await toPayment();
  const pay = await screen.findByRole("button", { name: /Оплатить/ });
  expect(screen.queryByText(/промокод/i)).not.toBeInTheDocument();
  expect(pay).toHaveTextContent("250 ₽");
  fireEvent.click(pay);
  await vi.waitFor(() => expect(go).toHaveBeenCalledWith("https://yoomoney.ru/checkout/payments/v2/contract?orderId=test_1"));
  const req = fn.mock.calls.find((c) => c[0] === "/api/orders");
  const payload = JSON.parse(String(req?.[1]?.body));
  expect(payload).not.toHaveProperty("promo_code");
  expect(payload).not.toHaveProperty("amount_rub");
  go.mockRestore();
});

it("показывает настоящий видео-пример независимо от загруженного фото", () => {
  const { container } = render(
    <ProductFlow
      product={{
        ...PRODUCT,
        example_url: "/api/products/noir/example?v=verified",
      }}
    />,
  );
  const example = screen.getByLabelText("Пример видео");
  expect(example.tagName).toBe("VIDEO");
  expect(example).toHaveAttribute(
    "src",
    "/api/products/noir/example?v=verified",
  );
  expect(container.querySelectorAll("video")).toHaveLength(1);
  expect(screen.queryByText(/Примерно так/)).not.toBeInTheDocument();
});

test("несколько фото: точное число, изменение порядка и снимок оформления", async () => {
  const go = vi.spyOn(nav, "go").mockImplementation(() => {});
  const fn = server({
    ...UPLOAD_OK,
    "GET /api/auth/me": ME,
    "POST /api/orders": ORDER,
    "POST /api/photos": [
      UPLOAD,
      { status: 201, body: { ...PHOTO, id: "second" } },
    ],
  });
  render(
    <ProductFlow
      product={{ ...PRODUCT, fields: [{ ...PRODUCT.fields[0]!, count: 2 }] }}
    />,
  );
  pick(file("first.jpg", "image/jpeg"));
  await screen.findByAltText("Фото, фото 1");
  expect(screen.getByRole("button", { name: "Продолжить" })).toBeDisabled();
  pick(file("second.jpg", "image/jpeg"));
  await vi.waitFor(() =>
    expect(screen.getByRole("button", { name: "Продолжить" })).toBeEnabled(),
  );
  fireEvent.click(screen.getByRole("button", { name: "Поднять фото 2 Фото" }));
  expect(screen.getByAltText("Фото, фото 1")).toHaveAttribute(
    "src",
    "/api/photos/second/image",
  );
  fireEvent.click(screen.getByRole("button", { name: "Продолжить" }));
  fireEvent.click(await screen.findByRole("button", { name: /Оплатить/ }));
  await vi.waitFor(() => expect(go).toHaveBeenCalled());
  const call = fn.mock.calls.find(([url]) => url === "/api/orders");
  expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({
    photo_inputs: { photo: ["second", "abc"] },
  });
  go.mockRestore();
});

test("текстовый шаблон не навязывает скрытую загрузку", async () => {
  server({ "GET /api/auth/me": ME });
  render(<ProductFlow product={{ ...PRODUCT, fields: [] }} />);
  expect(screen.queryByLabelText("Выбрать фото")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Продолжить" }));
  expect(await screen.findByRole("button", { name: /Оплатить/ })).toBeEnabled();
});

const PREVIEW_OK = {
  status: 200,
  body: {
    id: "fp1",
    photo_id: "abc",
    status: "succeeded",
    limit_reason: null,
    error_code: null,
    result: {
      face_shape_name: "Овальная",
      face_shape_note: "Сбалансированные пропорции.",
      color_type_name: "Мягкая осень",
      color_type_signs: "Тёплый приглушённый подтон.",
      summary: "Мягкий образ.",
      palette: [
        { name: "Персик", hex: "#E8B49A" },
        { name: "Олива", hex: "#7D8B5B" },
      ],
      look: {
        cut_name: "Удлинённое каре",
        cut_description: "Мягкие слои у лица.",
        shade_name: "Медово-русый",
        shade_hex: "#B88A58",
        technique_name: "Эйртач",
      },
      image_url: "/api/photos/abc/free-preview/image",
    },
  },
};

test("разбор: без примера видео, 3 шага с бесплатным мини-разбором, ссылка на главную", () => {
  server({ "GET /api/auth/me": ANON });
  render(<ProductFlow product={{ ...PRODUCT, slug: "razbor", title: "Разбор лица и стиля" }} />);
  expect(screen.queryByText("Пример видео")).toBeNull();
  expect(screen.getByText("Шаг 1 из 3")).toBeTruthy();
  expect(screen.getByText("Ваше фото")).toBeTruthy();
  expect(screen.getByText("Мини-разбор")).toBeTruthy();
  expect(screen.getByText("Оплата")).toBeTruthy();
  expect(screen.getByRole("link", { name: "MyFace Style" }).getAttribute("href")).toBe("/");
});

const WISH_FIELD = {
  type: "text" as const,
  key: "wish",
  label: "Хотите что-то конкретное?",
  required: false,
  help_text: "Учтём в одном-двух образах. Можно не заполнять.",
  placeholder: "Например: каскад, блонд",
  max_len: 200,
  default: "",
};

test("разбор: после фото показывает мини-разбор (вариант 3) и открывает оплату без поля пожеланий", async () => {
  const fn = server({
    ...UPLOAD_OK,
    "POST /api/photos/abc/free-preview": PREVIEW_OK,
    "POST /api/funnel": [{ status: 204, body: {} }, { status: 204, body: {} }],
    "GET /api/auth/me": ME,
  });
  render(
    <ProductFlow
      product={{
        ...PRODUCT,
        slug: "razbor",
        title: "Разбор лица и стиля",
        price_rub: 200,
        fields: [...PRODUCT.fields, WISH_FIELD],
      }}
    />,
  );
  expect(screen.queryByLabelText("Хотите что-то конкретное?")).toBeNull();
  pick(file("me.jpg", "image/jpeg"));
  await screen.findByText("Шаг 2 из 3");
  expect(await screen.findByText("Ваш типаж")).toBeTruthy();
  expect(screen.getByText("Овальная")).toBeTruthy();
  expect(screen.getByText("Мягкая осень")).toBeTruthy();
  expect(screen.getByText("Примеры образов из полного разбора")).toBeTruthy();
  expect(screen.getByAltText(/с водяным знаком/)).toHaveAttribute(
    "src",
    "/api/photos/abc/free-preview/image",
  );

  fireEvent.click(screen.getByRole("button", { name: /Открыть все 8 образов и PDF/ }));
  await screen.findByText("Шаг 3 из 3");
  // Поле пожеланий убрано с шага оплаты: только почта и промокод.
  expect(screen.queryByLabelText("Хотите что-то конкретное?")).toBeNull();
  expect(screen.getByText("Ваш заказ")).toBeTruthy();
  expect(screen.getByLabelText("Почта для PDF-разбора")).toBeTruthy();
  // Поле промокода свёрнуто по умолчанию за «Есть промокод?»
  expect(screen.queryByLabelText("Промокод")).toBeNull();
  expect(screen.getByRole("button", { name: "Есть промокод?" })).toBeTruthy();
  expect(fn.mock.calls.some(([u]) => u === "/api/funnel")).toBe(true);
});

test("разбор: при лимите мини-разбора спокойно переводит к оплате с пояснением", async () => {
  server({
    ...UPLOAD_OK,
    "POST /api/photos/abc/free-preview": {
      status: 200,
      body: {
        id: "fp2",
        photo_id: "abc",
        status: "limited",
        limit_reason: "device_limit",
        error_code: null,
        result: null,
      },
    },
    "POST /api/funnel": { status: 204, body: {} },
    "GET /api/auth/me": ME,
  });
  render(
    <ProductFlow
      product={{ ...PRODUCT, slug: "razbor", title: "Разбор лица и стиля", price_rub: 200 }}
    />,
  );
  pick(file("me.jpg", "image/jpeg"));
  await screen.findByText("Шаг 3 из 3");
  expect(screen.getByText(/Лимит бесплатного мини-разбора закончился/)).toBeTruthy();
  // Шаг 2 не выглядит готовым: нет кнопки «Показать», есть честная подпись, заголовок не открывается.
  expect(screen.queryByRole("button", { name: "Показать" })).toBeNull();
  expect(screen.getByText("Лимит исчерпан")).toBeTruthy();
  const step2 = screen.getByRole("button", { name: "Шаг 2" });
  expect(step2).toBeDisabled();
  expect(step2.textContent).not.toContain("✓");
  fireEvent.click(step2);
  expect(screen.getByText("Шаг 3 из 3")).toBeTruthy();
});

test("разбор: при сбое мини-разбора шаг 2 подписан «Недоступен» без кнопки «Показать»", async () => {
  server({
    ...UPLOAD_OK,
    "POST /api/photos/abc/free-preview": {
      status: 200,
      body: {
        id: "fp3",
        photo_id: "abc",
        status: "failed",
        limit_reason: null,
        error_code: "error",
        result: null,
      },
    },
    "POST /api/funnel": { status: 204, body: {} },
    "GET /api/auth/me": ME,
  });
  render(
    <ProductFlow
      product={{ ...PRODUCT, slug: "razbor", title: "Разбор лица и стиля", price_rub: 200 }}
    />,
  );
  pick(file("me.jpg", "image/jpeg"));
  await screen.findByText("Шаг 3 из 3");
  expect(screen.getByText(/Бесплатный мини-разбор сейчас недоступен/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Показать" })).toBeNull();
  expect(screen.getByText("Недоступен")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Шаг 2" })).toBeDisabled();
});

test("разбор: промокод применяется, кнопка Применить исчезает, сброса нет", async () => {
  server({
    ...UPLOAD_OK,
    "POST /api/photos/abc/free-preview": PREVIEW_OK,
    "POST /api/funnel": [{ status: 204, body: {} }, { status: 204, body: {} }],
    "POST /api/promo/check": {
      status: 200,
      body: { code: "PROMO100", price_rub: 100, base_price_rub: 200 },
    },
    "GET /api/auth/me": ME,
  });
  render(
    <ProductFlow
      product={{ ...PRODUCT, slug: "razbor", title: "Разбор лица и стиля", price_rub: 200 }}
    />,
  );
  pick(file("me.jpg", "image/jpeg"));
  await screen.findByText("Ваш типаж");
  fireEvent.click(screen.getByRole("button", { name: /Открыть все 8 образов и PDF/ }));
  await screen.findByText("Шаг 3 из 3");

  fireEvent.click(screen.getByRole("button", { name: "Есть промокод?" }));
  const promoInput = screen.getByLabelText("Промокод");
  fireEvent.change(promoInput, { target: { value: "PROMO100" } });
  const applyBtn = screen.getByRole("button", { name: "Применить" });
  fireEvent.click(applyBtn);

  expect(await screen.findByText("Промокод применён")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Применить" })).toBeNull();
  expect(screen.queryByRole("button", { name: /убрать|сброс/i })).toBeNull();
  expect(promoInput).toBeDisabled();
  expect(screen.getByRole("button", { name: /Оплатить.*100 ₽/ })).toBeTruthy();
});

test("разбор: промокод из ?promo=PROMO100 подхватывается автоматически на шаге оплаты", async () => {
  window.history.replaceState({}, "", "/s/razbor?promo=PROMO100");
  window.sessionStorage.clear();
  server({
    ...UPLOAD_OK,
    "POST /api/photos/abc/free-preview": PREVIEW_OK,
    "POST /api/funnel": [{ status: 204, body: {} }, { status: 204, body: {} }],
    "POST /api/promo/check": {
      status: 200,
      body: { code: "PROMO100", price_rub: 100, base_price_rub: 200 },
    },
    "GET /api/auth/me": ME,
  });
  render(
    <ProductFlow
      product={{ ...PRODUCT, slug: "razbor", title: "Разбор лица и стиля", price_rub: 200 }}
    />,
  );
  pick(file("me.jpg", "image/jpeg"));
  await screen.findByText("Ваш типаж");
  expect(screen.getByRole("button", { name: /Открыть все 8 образов и PDF.*100 ₽/ })).toBeTruthy();
  window.history.replaceState({}, "", "/");
  window.sessionStorage.clear();
});

test("разбор: заказ отправляется с почтой без поля пожеланий", async () => {
  const go = vi.spyOn(nav, "go").mockImplementation(() => {});
  document.cookie = "vg_csrf=tok123";
  const fetchMock = server({
    ...UPLOAD_OK,
    "POST /api/photos/abc/free-preview": PREVIEW_OK,
    "POST /api/funnel": [{ status: 204, body: {} }, { status: 204, body: {} }],
    "GET /api/auth/me": ME,
    "POST /api/orders": ORDER,
  });
  render(
    <ProductFlow
      product={{
        ...PRODUCT,
        slug: "razbor",
        title: "Разбор лица и стиля",
        fields: [...PRODUCT.fields, WISH_FIELD],
      }}
    />,
  );
  pick(file("me.jpg", "image/jpeg"));
  await screen.findByText("Ваш типаж");
  fireEvent.click(screen.getByRole("button", { name: /Открыть все 8 образов и PDF/ }));
  await screen.findByText("Шаг 3 из 3");
  const emailInput = await screen.findByLabelText("Почта для PDF-разбора");
  expect(emailInput).toHaveValue("me@example.com");
  fireEvent.click(screen.getByRole("checkbox", { name: /политику/ }));
  fireEvent.click(screen.getByRole("checkbox", { name: /согласие/ }));
  const payBtn = screen.getByRole("button", { name: /Оплатить/ });
  await vi.waitFor(() => expect(payBtn).toBeEnabled());
  fireEvent.click(payBtn);
  await vi.waitFor(() => expect(go).toHaveBeenCalled());
  const call = fetchMock.mock.calls.find((c) => c[0] === "/api/orders");
  const init = call?.[1] as RequestInit;
  expect(JSON.parse(init.body as string)).toEqual({
    photo_inputs: { photo: ["abc"] },
    product_slug: "razbor",
    inputs: { wish: "" },
    email: "me@example.com",
    privacy: true,
    pd_consent: true,
  });
  document.cookie = "vg_csrf=; max-age=0";
  go.mockRestore();
});


test("разбор: разовые сетевые/5xx ошибки при опросе мини-разбора переживает через ретраи", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let pollCalls = 0;
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${url}`;
    if (key === "POST /api/photos/uploads") {
      return new Response(
        JSON.stringify({ upload_id: "u1", url: "https://s3.test/b", fields: { key: "uploads/u1" } }),
        { status: 201 },
      );
    }
    if (key === "POST https://s3.test/b") return new Response("{}", { status: 200 });
    if (key === "POST /api/photos") return new Response(JSON.stringify(PHOTO), { status: 201 });
    if (key === "POST /api/photos/abc/free-preview") {
      return new Response(
        JSON.stringify({
          id: "fp-retry",
          photo_id: "abc",
          status: "running",
          limit_reason: null,
          error_code: null,
          result: null,
        }),
        { status: 202 },
      );
    }
    if (key === "GET /api/photos/abc/free-preview") {
      pollCalls += 1;
      if (pollCalls === 1) return new Response(JSON.stringify({ detail: "server_error" }), { status: 502 });
      if (pollCalls === 2) throw new TypeError("Failed to fetch");
      return new Response(JSON.stringify(PREVIEW_OK.body), { status: 200 });
    }
    if (key === "POST /api/funnel") return new Response(null, { status: 204 });
    if (key === "GET /api/auth/me") return new Response(JSON.stringify(ME.body), { status: 200 });
    throw new Error(`нет ответа для ${key}`);
  });
  vi.stubGlobal("fetch", fn);

  render(
    <ProductFlow
      product={{ ...PRODUCT, slug: "razbor", title: "Разбор лица и стиля", price_rub: 200 }}
    />,
  );
  pick(file("me.jpg", "image/jpeg"));
  await screen.findByText("Готовим ваш мини-разбор…");

  await vi.advanceTimersByTimeAsync(1600);
  await vi.advanceTimersByTimeAsync(1600);
  await vi.advanceTimersByTimeAsync(1600);

  expect(await screen.findByText("Ваш типаж")).toBeTruthy();
  expect(pollCalls).toBe(3);
  expect(screen.getByText("Шаг 2 из 3")).toBeTruthy();
});

test("разбор: восстанавливает фото и шаг из sessionStorage после перезагрузки", async () => {
  window.sessionStorage.setItem(
    "mfs_razbor_flow_v1",
    JSON.stringify({ photoInputs: { photo: ["abc"] }, step: 2 }),
  );
  server({
    "POST /api/photos/abc/free-preview": PREVIEW_OK,
    "POST /api/funnel": { status: 204, body: {} },
    "GET /api/auth/me": ME,
  });

  render(
    <ProductFlow
      product={{ ...PRODUCT, slug: "razbor", title: "Разбор лица и стиля", price_rub: 200 }}
    />,
  );

  expect(await screen.findByText("Шаг 2 из 3")).toBeTruthy();
  expect(await screen.findByText("Ваш типаж")).toBeTruthy();
  expect(screen.getByText("Овальная")).toBeTruthy();
});

test("разбор: если сохранённое в sessionStorage фото протухло (404), спокойно сбрасывает на шаг 1", async () => {
  window.sessionStorage.setItem(
    "mfs_razbor_flow_v1",
    JSON.stringify({ photoInputs: { photo: ["stale-id"] }, step: 2 }),
  );
  server({
    "POST /api/photos/stale-id/free-preview": {
      status: 404,
      body: { detail: "photo_not_found" },
    },
    "POST /api/funnel": { status: 204, body: {} },
    "GET /api/auth/me": ME,
  });

  render(
    <ProductFlow
      product={{ ...PRODUCT, slug: "razbor", title: "Разбор лица и стиля", price_rub: 200 }}
    />,
  );

  expect(await screen.findByText("Шаг 1 из 3")).toBeTruthy();
  expect(await screen.findByLabelText("Выбрать фото")).toBeTruthy();
  expect(window.sessionStorage.getItem("mfs_razbor_flow_v1")).toBeNull();
});

test("разбор P0: ошибки валидации на шаге оплаты отправляют checkout_validation_error без PII", async () => {
  const fn = server({
    ...UPLOAD_OK,
    "POST /api/photos/abc/free-preview": PREVIEW_OK,
    "POST /api/funnel": [
      { status: 204, body: {} },
      { status: 204, body: {} },
      { status: 204, body: {} },
      { status: 204, body: {} },
      { status: 204, body: {} },
      { status: 204, body: {} },
    ],
    "GET /api/auth/me": { status: 401, body: { detail: "login_required" } },
  });

  render(
    <ProductFlow
      product={{ ...PRODUCT, slug: "razbor", title: "Разбор лица и стиля", price_rub: 200 }}
    />,
  );
  pick(file("me.jpg", "image/jpeg"));
  await screen.findByText("Ваш типаж");
  fireEvent.click(screen.getByRole("button", { name: /Открыть все 8 образов и PDF/ }));
  await screen.findByText("Шаг 3 из 3");

  // 1) Невалидная почта -> email_invalid (и никогда сам email)
  fireEvent.change(screen.getByLabelText("Почта для PDF-разбора"), {
    target: { value: "bad-secret-email" },
  });
  fireEvent.click(screen.getByRole("button", { name: /Оплатить/ }));

  // 2) Валидная почта, нет privacy -> privacy_missing
  fireEvent.change(screen.getByLabelText("Почта для PDF-разбора"), {
    target: { value: "real@example.com" },
  });
  fireEvent.click(screen.getByRole("button", { name: /Оплатить/ }));

  // 3) Есть privacy, нет pd_consent -> pd_consent_missing
  fireEvent.click(screen.getByRole("checkbox", { name: /политику/ }));
  fireEvent.click(screen.getByRole("button", { name: /Оплатить/ }));

  const funnelBodies = fn.mock.calls
    .filter(([u]) => u === "/api/funnel")
    .map(([, init]) => String(init?.body ?? ""));
  expect(funnelBodies).toContain(
    JSON.stringify({ step: "checkout_validation_error", reason: "email_invalid" }),
  );
  expect(funnelBodies).toContain(
    JSON.stringify({ step: "checkout_validation_error", reason: "privacy_missing" }),
  );
  expect(funnelBodies).toContain(
    JSON.stringify({ step: "checkout_validation_error", reason: "pd_consent_missing" }),
  );
  expect(funnelBodies.join(" ")).not.toContain("bad-secret-email");
  expect(funnelBodies.join(" ")).not.toContain("real@example.com");
});
