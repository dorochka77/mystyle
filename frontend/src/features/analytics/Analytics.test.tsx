import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { Analytics } from "@/features/analytics/Analytics";

afterEach(() => {
  localStorage.clear();
  document.cookie = "vg_analytics=; Path=/; Max-Age=0";
  delete (window as { ym?: unknown }).ym;
  document.head.querySelectorAll("script").forEach((s) => s.remove());
});

const tagLoaded = () =>
  !!document.head.querySelector('script[src*="mc.yandex.ru"]');

test("без номера счётчика показываем плашку технических cookie и Метрику не грузим", async () => {
  render(<Analytics id="" />);
  expect(await screen.findByRole("dialog")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Принять" }));
  expect(tagLoaded()).toBe(false);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("до согласия Метрика не грузится, после — грузится", async () => {
  render(<Analytics id="123" />);
  expect(await screen.findByRole("dialog")).toBeInTheDocument();
  expect(tagLoaded()).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Согласен" }));
  expect(tagLoaded()).toBe(true);
  expect(localStorage.getItem("vg_analytics")).toBe("yes");
  expect(document.cookie).toContain("vg_analytics=yes");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("отказ запоминаем и не грузим", async () => {
  render(<Analytics id="123" />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Только необходимые" }),
  );
  expect(tagLoaded()).toBe(false);
  expect(localStorage.getItem("vg_analytics")).toBe("no");
  expect(document.cookie).toContain("vg_analytics=no");
});

test("если cookie с ответом уже есть, плашку не показываем", async () => {
  document.cookie = "vg_analytics=yes; Path=/";
  render(<Analytics id="123" />);
  await waitFor(() => {
    expect(tagLoaded()).toBe(true);
  });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("старый ответ из localStorage переносим в cookie и плашку не показываем", async () => {
  localStorage.setItem("vg_analytics", "no");
  render(<Analytics id="123" />);
  await waitFor(() => {
    expect(document.cookie).toContain("vg_analytics=no");
  });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(tagLoaded()).toBe(false);
});
