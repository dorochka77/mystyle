import { BLOG_PAGES } from "./data/blog";
import { BLOG_PART_2 } from "./data/blog-2";
import { BLOG_PART_3 } from "./data/blog-3";
import { COLORING_PAGES } from "./data/coloring";
import { COLORING_PART_2 } from "./data/coloring-2";
import { COMMERCIAL_PAGES } from "./data/commercial";
import { HAIRCUTS_PART_1 } from "./data/haircuts-1";
import { HAIRCUTS_PART_2 } from "./data/haircuts-2";
import { HAIRCUTS_PART_3 } from "./data/haircuts-3";
import { HAIRCUTS_PART_4 } from "./data/haircuts-4";
import { HUB_PAGES } from "./data/hubs";
import type { SeoPageData } from "./types";

export { HUB_PAGES };

export const HAIRCUT_PAGES: SeoPageData[] = [
  ...HAIRCUTS_PART_1,
  ...HAIRCUTS_PART_2,
  ...HAIRCUTS_PART_3,
  ...HAIRCUTS_PART_4,
];
export const ALL_COLORING_PAGES: SeoPageData[] = [...COLORING_PAGES, ...COLORING_PART_2];
export const ALL_BLOG_PAGES: SeoPageData[] = [...BLOG_PAGES, ...BLOG_PART_2, ...BLOG_PART_3];
export const ALL_COMMERCIAL_PAGES: SeoPageData[] = COMMERCIAL_PAGES;

export const ALL_SEO_PAGES: SeoPageData[] = [
  ...ALL_COMMERCIAL_PAGES,
  ...HAIRCUT_PAGES,
  ...ALL_COLORING_PAGES,
  ...ALL_BLOG_PAGES,
];

const BY_PATH = new Map<string, SeoPageData>(ALL_SEO_PAGES.map((p) => [p.path, p]));

export function getSeoPageByPath(path: string): SeoPageData | undefined {
  return BY_PATH.get(path);
}

export function getHaircutBySlug(slug: string): SeoPageData | undefined {
  return HAIRCUT_PAGES.find((p) => p.slug === slug);
}

export function getColoringBySlug(slug: string): SeoPageData | undefined {
  return ALL_COLORING_PAGES.find((p) => p.slug === slug);
}

export function getBlogBySlug(slug: string): SeoPageData | undefined {
  return ALL_BLOG_PAGES.find((p) => p.slug === slug);
}

export function getCommercialBySlug(slug: string): SeoPageData | undefined {
  return ALL_COMMERCIAL_PAGES.find((p) => p.slug === slug);
}

export function resolveRelatedPages(page: SeoPageData): SeoPageData[] {
  return page.relatedPaths
    .map((path) => BY_PATH.get(path))
    .filter((item): item is SeoPageData => item !== undefined);
}
