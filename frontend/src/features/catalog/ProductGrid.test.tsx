import { render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ProductGrid } from "@/features/catalog/ProductGrid";

const card = (slug: string, title: string, kind: "photo" | "video" = "video") => ({
  slug,
  title,
  description: "",
  duration_s: 12,
  price_rub: 450,
  poster_url: `/api/products/${slug}/poster?v=1`,
  example_url: `/api/products/${slug}/example?v=1`,
  preview_url: `/api/products/${slug}/preview?v=1`,
  kind,
  category_slug: "memories",
  category_name: "Воспоминания",
  category_sort_order: 1,
});

afterEach(() => vi.unstubAllGlobals());

test("плитки ведут на страницу шаблона, показывают кадр, название и тип, без цены и длины", () => {
  render(
    <ProductGrid
      products={[card("rain", "Под дождём"), card("card", "Открытка", "photo")]}
    />,
  );
  expect(screen.getByRole("link", { name: /Под дождём/ })).toHaveAttribute("href", "/s/rain");
  expect(document.querySelector('img[src="/api/products/rain/poster?v=1"]')).not.toBeNull();
  expect(document.querySelector('img[src="/api/products/card/poster?v=1"]')).not.toBeNull();
  expect(document.querySelector("video")).toBeNull();
  expect(screen.queryByText(/₽|сек/)).toBeNull();
  expect(screen.getByText("видео")).toBeInTheDocument();
  expect(screen.getByText("фото")).toBeInTheDocument();
});

test("у видео в зоне видимости запускается тихое превью, у фото его нет", async () => {
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(private cb: IntersectionObserverCallback) {}
      observe(target: Element) {
        this.cb(
          [{ isIntersecting: true, target } as IntersectionObserverEntry],
          this as unknown as IntersectionObserver,
        );
      }
      unobserve() {}
      disconnect() {}
      takeRecords() {
        return [];
      }
      root = null;
      rootMargin = "";
      thresholds = [];
    },
  );
  render(
    <ProductGrid
      products={[card("rain", "Под дождём"), card("card", "Открытка", "photo")]}
    />,
  );
  expect(await screen.findByRole("link", { name: /Под дождём/ })).toBeInTheDocument();
  const preview = document.querySelector('video[src="/api/products/rain/preview?v=1"]') as HTMLVideoElement | null;
  expect(preview).not.toBeNull();
  expect(preview?.muted).toBe(true);
  expect(preview?.loop).toBe(true);
  expect(document.querySelector('video[src="/api/products/card/preview?v=1"]')).toBeNull();
});
