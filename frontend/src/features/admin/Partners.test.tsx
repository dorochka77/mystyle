import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Partners, partnerLink, toKopecks } from "@/features/admin/Partners";
import type { Layout } from "@/features/admin/AdminShell";

const layout: Layout = (content, options) => (
  <>
    {options?.toolbar}
    {options?.back && <button onClick={options.back}>Назад</button>}
    {content}
  </>
);

const anya = {
  id: 1,
  slug: "anya",
  name: "Аня",
  percent: 50,
  note: "",
  is_active: true,
  created_at: "2026-12-10T10:00:00Z",
  clicks: 40,
  orders: 3,
  revenue_kopecks: 59700,
  accrued_kopecks: 29850,
  paid_kopecks: 10000,
  balance_kopecks: 19850,
};

type Call = { url: string; method: string; body: unknown };

function mock(items = [anya]) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = (init?.method ?? "GET").toUpperCase();
      calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      if (url.startsWith("/api/admin/partners?")) {
        return new Response(JSON.stringify({ period: "all", items }), { status: 200 });
      }
      if (url === "/api/admin/partners/1/payouts" && method === "GET") {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url === "/api/admin/partners/1/payouts" && method === "POST") {
        return new Response(JSON.stringify({ id: "p1", amount_kopecks: 150000, paid_on: "2026-12-13", note: "", created_at: "2026-12-13T10:00:00Z" }), { status: 201 });
      }
      if (url === "/api/admin/partners" && method === "POST") {
        return new Response(JSON.stringify({ ...anya, id: 2, slug: "vika" }), { status: 201 });
      }
      return new Response(JSON.stringify({ detail: "not_found" }), { status: 404 });
    }),
  );
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe("toKopecks", () => {
  it("переводит рубли в копейки", () => {
    expect(toKopecks("1500")).toBe(150000);
    expect(toKopecks("99,5")).toBe(9950);
    expect(toKopecks("1 000")).toBe(100000);
  });
  it("не принимает пустое, ноль и мусор", () => {
    expect(toKopecks("")).toBeNull();
    expect(toKopecks("0")).toBeNull();
    expect(toKopecks("-5")).toBeNull();
    expect(toKopecks("abc")).toBeNull();
  });
});

describe("Partners", () => {
  it("ссылка блогера ведёт на главную с ref", () => {
    expect(partnerLink("anya")).toBe("https://myfacestyle.ru/?ref=anya");
  });

  it("показывает таблицу: клики, оплаты, начислено, выплачено, к выплате", async () => {
    mock();
    render(<Partners layout={layout} />);
    const row = await screen.findByRole("button", { name: "Открыть партнёра Аня" }).catch(() => null);
    const name = row ?? (await screen.findAllByText("Аня"))[0];
    expect(name).toBeInTheDocument();
    expect((await screen.findAllByText("40")).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/298,50/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/198,50/).length).toBeGreaterThan(0);
  });

  it("копирует ссылку кнопкой", async () => {
    mock();
    const writeText = vi.fn(async () => undefined);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    render(<Partners layout={layout} />);
    const buttons = await screen.findAllByRole("button", { name: "Скопировать ссылку anya" });
    fireEvent.click(buttons[0]!);
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("https://myfacestyle.ru/?ref=anya"));
  });

  it("создаёт партнёра с процентом по умолчанию 50", async () => {
    const calls = mock();
    render(<Partners layout={layout} />);
    fireEvent.click(await screen.findByRole("button", { name: "Добавить партнёра" }));
    const form = await screen.findByRole("form", { name: "Новый партнёр" });
    fireEvent.change(within(form).getByLabelText(/Имя блогера/), { target: { value: "Вика" } });
    fireEvent.change(within(form).getByLabelText(/Адрес ссылки/), { target: { value: "vika" } });
    expect(within(form).getByLabelText(/Процент/)).toHaveValue("50");
    fireEvent.click(within(form).getByRole("button", { name: "Создать" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url === "/api/admin/partners")).toBe(true));
    const post = calls.find((c) => c.method === "POST" && c.url === "/api/admin/partners");
    expect(post?.body).toEqual({ name: "Вика", slug: "vika", percent: 50, note: "" });
  });

  it("отмечает выплату в копейках с датой", async () => {
    const calls = mock();
    render(<Partners layout={layout} />);
    const names = await screen.findAllByText("Аня");
    fireEvent.click(names[0]!);
    const form = await screen.findByRole("form", { name: "Отметить выплату" });
    fireEvent.change(within(form).getByLabelText(/Сумма/), { target: { value: "1500" } });
    fireEvent.change(within(form).getByLabelText(/Дата/), { target: { value: "2026-12-13" } });
    fireEvent.click(within(form).getByRole("button", { name: "Отметить выплату" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/payouts"))).toBe(true));
    const post = calls.find((c) => c.method === "POST" && c.url.endsWith("/payouts"));
    expect(post?.body).toEqual({ amount_kopecks: 150000, paid_on: "2026-12-13", note: "" });
  });

  it("пустая таблица подсказывает, что делать", async () => {
    mock([]);
    render(<Partners layout={layout} />);
    expect(await screen.findByText(/Партнёров пока нет/)).toBeInTheDocument();
  });
});

describe("Partners: мобильный список", () => {
  it("в строке нет кнопки внутри кнопки, открытие и копирование работают", async () => {
    mock();
    const writeText = vi.fn(async () => undefined);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    const { container } = render(<Partners layout={layout} />);
    const copy = (await screen.findAllByRole("button", { name: "Скопировать ссылку anya" }))[0]!;
    expect(container.querySelector("button button")).toBeNull();
    expect(copy.parentElement?.closest("button")).toBeNull();
    fireEvent.click(copy);
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("https://myfacestyle.ru/?ref=anya"));
    expect(screen.queryByText("Отметить выплату")).toBeNull();
    const item = copy.closest("li")!;
    const open = item.querySelector<HTMLButtonElement>('button[aria-label="Открыть партнёра Аня"]')!;
    expect(open).not.toBeNull();
    expect(open.contains(copy)).toBe(false);
    fireEvent.click(open);
    expect(await screen.findByRole("form", { name: "Отметить выплату" })).toBeInTheDocument();
  });
});
