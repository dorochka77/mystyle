import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ColorsOffer } from "@/features/order/ColorsOffer";
import { colorsPending, type ColorSet } from "@/features/order/razbor";
import { nav } from "@/features/order/orders";

const look = (i: number, cut: string) => ({
  key: `studio_${i}`,
  cut: { id: cut, name: cut === "bob" ? "Боб" : "Пикси" },
  shade: { id: "honey", name: "Мёд" },
  technique: { id: "airtouch", name: "Эйртач" },
});
const LOOKS = [look(1, "bob"), look(2, "pixie")];
const VARIANTS = ["studio_1", "studio_2"];

const set = (status: ColorSet["status"], extra: string[] = []): ColorSet => ({
  look: "studio_1",
  status,
  order_id: "c1",
  looks: [1, 2, 3, 4].map((k) => ({ ...look(1, "bob"), key: `studio_1_c${k}`, shade: { id: `s${k}`, name: `Оттенок ${k}` } })).filter(
    (l) => status !== "done" || extra.includes(l.key),
  ),
});

const props = (sets: ColorSet[] = [], variants = VARIANTS) => ({
  orderId: "o1",
  looks: LOOKS,
  variants,
  versions: {},
  sets,
  price: 99,
});

const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("ColorsOffer", () => {
  it("выбор образа из разбора и оплата 99 ₽ отдельным заказом", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      reply({ id: "c1", status: "awaiting_payment", payment: { status: "pending", confirmation_url: "https://auth.robokassa.ru/pay?x=1" } }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const go = vi.spyOn(nav, "go").mockImplementation(() => {});
    render(<ColorsOffer {...props()} />);
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(2);
    expect(radios[0]).toHaveAttribute("aria-checked", "true");
    fireEvent.click(radios[1]!);
    expect(radios[1]).toHaveAttribute("aria-checked", "true");
    fireEvent.click(screen.getByRole("button", { name: "4 оттенка за 99 ₽" }));
    await vi.waitFor(() => expect(go).toHaveBeenCalledWith("https://auth.robokassa.ru/pay?x=1"));
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(String(url)).toBe("/api/orders/o1/razbor/colors");
    expect(JSON.parse(String((init as RequestInit).body))).toEqual({ look: "studio_2" });
    expect(screen.getByRole("link", { name: "оферте" })).toHaveAttribute("href", "/offer");
  });

  it("готовый набор: 4 картинки в галерее, этот образ больше не предлагаем", () => {
    const keys = ["studio_1_c1", "studio_1_c2", "studio_1_c3", "studio_1_c4"];
    render(<ColorsOffer {...props([set("done", keys)], [...VARIANTS, ...keys])} />);
    expect(screen.getByText(/Готово: образ 1, боб в 4 оттенках/)).toBeInTheDocument();
    expect(screen.getByAltText("образ 1, боб, Оттенок 1")).toHaveAttribute("src", "/api/orders/o1/razbor/images/studio_1_c1");
    expect(screen.getAllByRole("radio")).toHaveLength(1);
  });

  it("набор рисуется: блок становится экраном «Делаем», выбор образа спрятан, страница опрашивает сервер", () => {
    render(<ColorsOffer {...props([set("running")])} />);
    expect(screen.getByRole("status")).toHaveTextContent("Делаем образ 1, боб в 4 оттенках");
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
    expect(screen.queryAllByRole("radio")).toHaveLength(0);
    expect(colorsPending([set("running")])).toBe(true);
    expect(colorsPending([set("awaiting_payment"), set("done")])).toBe(false);
  });

  it("сбой: обещаем вернуть 99 ₽ и даём выбрать образ снова", () => {
    render(<ColorsOffer {...props([set("failed")])} />);
    expect(screen.getByText(/Вернём 99 ₽ на карту/)).toBeInTheDocument();
    expect(screen.getAllByRole("radio")).toHaveLength(2);
  });

  it("без цены (старый сервер) блока нет", () => {
    const { container } = render(<ColorsOffer {...props()} price={0} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("берёт название стрижки в заголовке из самого набора цветов, если основной образ обновили", () => {
    const keys = ["studio_1_c1", "studio_1_c2", "studio_1_c3", "studio_1_c4"];
    const colorSet: ColorSet = {
      look: "studio_1",
      status: "done",
      order_id: "c1",
      looks: keys.map((k, i) => ({
        key: k,
        cut: { id: "long_layers", name: "Длинные слои" },
        shade: { id: `s${i + 1}`, name: `Оттенок ${i + 1}` },
        technique: { id: "tone", name: "Тон в тон" },
      })),
    };
    const p = props([colorSet], [...VARIANTS, ...keys]);
    p.looks = [{ ...look(1, "bob"), cut: { id: "cascade", name: "Каскад" } }];
    render(<ColorsOffer {...p} />);
    expect(screen.getByText(/Готово: образ 1, длинные слои в 4 оттенках/)).toBeInTheDocument();
    expect(screen.queryByText(/каскад в 4 оттенках/i)).not.toBeInTheDocument();
  });
});
