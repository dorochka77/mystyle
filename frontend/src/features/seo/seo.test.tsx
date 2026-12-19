import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { GET as getRobots } from "../../../app/robots.txt/route";
import sitemap from "../../../app/sitemap";
import { HubPageView } from "./components/HubPageView";
import { SeoPageView } from "./components/SeoPageView";
import {
  ALL_COMMERCIAL_PAGES,
  ALL_SEO_PAGES,
  HAIRCUT_PAGES,
  HUB_PAGES,
  getHaircutBySlug,
  resolveRelatedPages,
} from "./registry";

describe("SEO Wave 1 architecture", () => {
  it("registers all 15 Wave 1 pages and 3 hubs with unique paths, titles and valid cross-links", () => {
    expect(ALL_SEO_PAGES).toHaveLength(15);
    expect(Object.keys(HUB_PAGES)).toHaveLength(3);

    const paths = new Set(ALL_SEO_PAGES.map((p) => p.path));
    const titles = new Set(ALL_SEO_PAGES.map((p) => p.title));
    expect(paths.size).toBe(15);
    expect(titles.size).toBe(15);

    const validTargets = new Set([...paths, ...Object.values(HUB_PAGES).map((h) => h.path)]);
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

  it("renders a pillar page with CTA, trust line, FAQ, comparison table and JSON-LD", () => {
    const kare = getHaircutBySlug("kare");
    expect(kare).toBeDefined();
    if (!kare) return;
    const { container } = render(<SeoPageView page={kare} relatedPages={resolveRelatedPages(kare)} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/каре/i);
    expect(screen.getAllByText(/Работает прямо в браузере/i).length).toBeGreaterThanOrEqual(1);
    const ctas = screen.getAllByRole("link", { name: /Примерить на своём фото бесплатно/i });
    expect(ctas[0]?.getAttribute("href")).toBe("/s/razbor");
    const scripts = container.querySelectorAll('script[type="application/ld+json"]');
    expect(scripts.length).toBe(1);
    expect(scripts[0]?.textContent).toContain("BreadcrumbList");
    expect(scripts[0]?.textContent).toContain("FAQPage");
    expect(scripts[0]?.textContent).toContain("Article");
  });

  it("renders hub page with published links and CollectionPage JSON-LD", () => {
    const { container } = render(
      <HubPageView
        hub={HUB_PAGES.strizhki}
        pages={HAIRCUT_PAGES}
        commercialPages={ALL_COMMERCIAL_PAGES}
      />,
    );
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/Каталог женских стрижек/i);
    expect(container.querySelector('a[href="/strizhki/kare"]')).not.toBeNull();
    expect(container.querySelector('script[type="application/ld+json"]')?.textContent).toContain(
      "CollectionPage",
    );
  });

  it("generates robots.txt with Yandex Clean-param and sitemap with all Wave 1 URLs", async () => {
    const res = getRobots();
    const text = await res.text();
    expect(text).toContain("Clean-param: utm_source&utm_medium");
    expect(text).toContain("Sitemap: https://myfacestyle.ru/sitemap.xml");
    expect(text).not.toContain("Disallow: /s/");

    const urls = sitemap().map((e) => e.url);
    expect(urls).toContain("https://myfacestyle.ru/");
    expect(urls).toContain("https://myfacestyle.ru/strizhki");
    expect(urls).toContain("https://myfacestyle.ru/strizhki/kare");
    expect(urls).toContain("https://myfacestyle.ru/okrashivanie/airtouch");
    expect(urls).toContain("https://myfacestyle.ru/podbor-strizhki-po-foto");
    expect(urls).toContain("https://myfacestyle.ru/blog/strizhki-dlya-kruglogo-lica");
    expect(urls.length).toBe(24);
  });
});
