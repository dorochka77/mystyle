import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import MethodologyPage from "../../../app/kak-ustroen-razbor/page";
import { GET as getRobots } from "../../../app/robots.txt/route";
import sitemap from "../../../app/sitemap";
import { HubPageView } from "./components/HubPageView";
import { SeoPageView } from "./components/SeoPageView";
import {
  ALL_BLOG_PAGES,
  ALL_COLORING_PAGES,
  ALL_COMMERCIAL_PAGES,
  ALL_SEO_PAGES,
  HAIRCUT_PAGES,
  HUB_PAGES,
  getBlogBySlug,
  getColoringBySlug,
  getHaircutBySlug,
  resolveRelatedPages,
} from "./registry";

describe("SEO Wave 1 + Wave 2 architecture", () => {
  it("registers all 37 SEO pages and 3 hubs with unique paths, titles and valid cross-links", () => {
    expect(ALL_COMMERCIAL_PAGES).toHaveLength(5);
    expect(HAIRCUT_PAGES).toHaveLength(16);
    expect(ALL_COLORING_PAGES).toHaveLength(7);
    expect(ALL_BLOG_PAGES).toHaveLength(9);
    expect(ALL_SEO_PAGES).toHaveLength(37);
    expect(Object.keys(HUB_PAGES)).toHaveLength(3);

    const paths = new Set(ALL_SEO_PAGES.map((p) => p.path));
    const titles = new Set(ALL_SEO_PAGES.map((p) => p.title));
    expect(paths.size).toBe(37);
    expect(titles.size).toBe(37);

    const validTargets = new Set([
      ...paths,
      ...Object.values(HUB_PAGES).map((h) => h.path),
      "/kak-ustroen-razbor",
    ]);
    for (const page of ALL_SEO_PAGES) {
      expect(page.description.length).toBeGreaterThanOrEqual(80);
      expect(page.faq.length).toBeGreaterThanOrEqual(4);
      expect(page.fitTable.length).toBeGreaterThanOrEqual(4);
      expect(page.masterPhrases.length).toBeGreaterThanOrEqual(4);
      for (const rel of page.relatedPaths) {
        expect(validTargets.has(rel), `invalid relatedPath ${rel} in ${page.path}`).toBe(true);
      }
    }
  });

  it("renders Wave 1 & Wave 2 pillar pages with CTA, trust line, FAQ, comparison table and JSON-LD", () => {
    for (const page of [
      getHaircutBySlug("kare"),
      getHaircutBySlug("garson"),
      getColoringBySlug("shatush"),
      getBlogBySlug("kak-podgotovit-foto-dlya-razbora"),
    ]) {
      expect(page).toBeDefined();
      if (!page) continue;
      const { container, unmount } = render(
        <SeoPageView page={page} relatedPages={resolveRelatedPages(page)} />,
      );
      expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(page.h1);
      expect(screen.getAllByText(/Работает прямо в браузере/i).length).toBeGreaterThanOrEqual(1);
      const ctas = screen.getAllByRole("link", { name: /Примерить на своём фото бесплатно/i });
      expect(ctas[0]?.getAttribute("href")).toBe("/s/razbor");
      const scripts = container.querySelectorAll('script[type="application/ld+json"]');
      expect(scripts.length).toBe(1);
      expect(scripts[0]?.textContent).toContain("BreadcrumbList");
      expect(scripts[0]?.textContent).toContain("FAQPage");
      expect(scripts[0]?.textContent).toContain("Article");
      unmount();
    }
  });

  it("renders /kak-ustroen-razbor methodology page with privacy facts, CTA and JSON-LD", () => {
    const { container } = render(<MethodologyPage />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/Как устроен разбор/i);
    expect(screen.getAllByText(/Работает прямо в браузере/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Никакой биометрии лица/i)).toBeInTheDocument();
    expect(container.querySelector('a[href="/privacy"]')).not.toBeNull();
    const scripts = container.querySelectorAll('script[type="application/ld+json"]');
    expect(scripts.length).toBe(1);
    expect(scripts[0]?.textContent).toContain("BreadcrumbList");
    expect(scripts[0]?.textContent).toContain("FAQPage");
    expect(scripts[0]?.textContent).toContain("Article");
  });

  it("renders hub page with published links, methodology link and CollectionPage JSON-LD", () => {
    const { container } = render(
      <HubPageView
        hub={HUB_PAGES.strizhki}
        pages={HAIRCUT_PAGES}
        commercialPages={ALL_COMMERCIAL_PAGES}
      />,
    );
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/Каталог женских стрижек/i);
    expect(container.querySelector('a[href="/strizhki/kare"]')).not.toBeNull();
    expect(container.querySelector('a[href="/strizhki/garson"]')).not.toBeNull();
    expect(container.querySelector('a[href="/kak-ustroen-razbor"]')).not.toBeNull();
    expect(container.querySelector('script[type="application/ld+json"]')?.textContent).toContain(
      "CollectionPage",
    );
  });

  it("generates robots.txt with Yandex Clean-param and sitemap with all 47 URLs", async () => {
    const res = getRobots();
    const text = await res.text();
    expect(text).toContain("Clean-param: utm_source&utm_medium");
    expect(text).toContain("Sitemap: https://myfacestyle.ru/sitemap.xml");
    expect(text).not.toContain("Disallow: /s/");

    const urls = sitemap().map((e) => e.url);
    expect(urls).toContain("https://myfacestyle.ru/");
    expect(urls).toContain("https://myfacestyle.ru/kak-ustroen-razbor");
    expect(urls).toContain("https://myfacestyle.ru/strizhki");
    expect(urls).toContain("https://myfacestyle.ru/strizhki/kare");
    expect(urls).toContain("https://myfacestyle.ru/strizhki/garson");
    expect(urls).toContain("https://myfacestyle.ru/strizhki/korotkie-strizhki-posle-40");
    expect(urls).toContain("https://myfacestyle.ru/okrashivanie/airtouch");
    expect(urls).toContain("https://myfacestyle.ru/okrashivanie/shatush");
    expect(urls).toContain("https://myfacestyle.ru/okrashivanie/kolorirovanie");
    expect(urls).toContain("https://myfacestyle.ru/podbor-strizhki-po-foto");
    expect(urls).toContain("https://myfacestyle.ru/blog/strizhki-dlya-kruglogo-lica");
    expect(urls).toContain("https://myfacestyle.ru/blog/strizhki-dlya-ovalnogo-lica");
    expect(urls).toContain("https://myfacestyle.ru/blog/pochemu-virtualnaya-primerka-otlichaetsya-ot-salona");
    expect(urls.length).toBe(47);
    expect(new Set(urls).size).toBe(47);
  });
});
