import { render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { SharedVideoView } from "@/features/share/SharedVideoView";

afterEach(() => vi.unstubAllGlobals());

function reply(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status })),
  );
}

const READY = {
  sender: "Маша",
  message: "С Новым годом!",
  product_title: "Кино",
  state: "ready",
  video_expires_at: "2026-12-23T12:00:00Z",
  product_slug: "kino",
};

test("по ссылке: только видео в нашем плеере, скачать и «сделать такое же»", async () => {
  reply(200, READY);
  render(<SharedVideoView token="tok123" />);
  const video = await screen.findByLabelText("Видео «Кино»");
  expect(video).toHaveAttribute("src", "/api/share/tok123/video");
  expect((video as HTMLVideoElement).controls).toBe(false);
  expect(screen.getByRole("link", { name: "Скачать" })).toHaveAttribute(
    "href",
    "/api/share/tok123/video?download=true",
  );
  expect(
    screen.getByRole("link", { name: "Сделать такое же видео со своим лицом" }),
  ).toHaveAttribute("href", "/s/kino?utm_source=share");
  expect(screen.getByText(/Скачать можно до/)).toHaveTextContent("23.12.2026, 15:00 МСК");
  // Подарочных подписей больше нет.
  expect(screen.queryByText(/Маша|С Новым годом/)).not.toBeInTheDocument();
});

test("пока создаётся — без видео и скачивания", async () => {
  reply(200, { ...READY, state: "preparing" });
  render(<SharedVideoView token="tok123" />);
  expect(await screen.findByText("Видео ещё создаётся.")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Скачать" })).not.toBeInTheDocument();
});

test("закрытая или неверная ссылка — понятный текст и путь на сайт", async () => {
  reply(404, { detail: "not_found" });
  render(<SharedVideoView token="bad" />);
  expect(await screen.findByText(/владелец закрыл к ней доступ/)).toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: "Сделать такое же видео со своим лицом" }),
  ).toHaveAttribute("href", "/?utm_source=share");
});

test.each(["expired", "unavailable"])("нет скачивания для состояния %s", async (state) => {
  reply(200, { ...READY, state, product_slug: null });
  render(<SharedVideoView token="tok123" />);
  expect(await screen.findByText(/недоступно/)).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Скачать" })).not.toBeInTheDocument();
});
