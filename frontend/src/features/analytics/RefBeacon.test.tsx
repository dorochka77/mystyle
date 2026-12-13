import { render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RefBeacon, refFromSearch } from "@/features/analytics/RefBeacon";

describe("refFromSearch", () => {
  it("берёт адрес ссылки блогера", () => {
    expect(refFromSearch("?ref=anya")).toBe("anya");
    expect(refFromSearch("?utm=1&ref=Anya-2")).toBe("anya-2");
  });
  it("не принимает лишнее", () => {
    expect(refFromSearch("")).toBeNull();
    expect(refFromSearch("?ref=")).toBeNull();
    expect(refFromSearch("?ref=a b")).toBeNull();
    expect(refFromSearch("?ref=<script>")).toBeNull();
    expect(refFromSearch("?ref=" + "a".repeat(41))).toBeNull();
  });
});

describe("RefBeacon", () => {
  const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
  beforeEach(() => vi.stubGlobal("fetch", fetchMock));
  afterEach(() => {
    vi.unstubAllGlobals();
    fetchMock.mockClear();
    window.history.pushState({}, "", "/");
  });

  it("отправляет переход по ссылке блогера один раз", () => {
    window.history.pushState({}, "", "/?ref=anya");
    render(<RefBeacon />);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/partners/click");
    expect(JSON.parse(String(init.body))).toEqual({ ref: "anya" });
  });

  it("без ref ничего не отправляет", () => {
    window.history.pushState({}, "", "/?utm=1");
    render(<RefBeacon />);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
