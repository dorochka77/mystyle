import type { MetadataRoute } from "next";
import {
  ALL_BLOG_PAGES,
  ALL_COLORING_PAGES,
  ALL_COMMERCIAL_PAGES,
  HAIRCUT_PAGES,
  HUB_PAGES,
} from "@/features/seo/registry";
import { SITE_URL } from "@/shared/seo";

const LEGAL_PAGES: [string, number][] = [
  ["/offer", 0.3],
  ["/privacy", 0.2],
  ["/consent", 0.2],
  ["/cookies", 0.2],
  ["/requisites", 0.2],
];

const LAST_MODIFIED = new Date("2026-12-19");

export default function sitemap(): MetadataRoute.Sitemap {
  const entries: MetadataRoute.Sitemap = [
    {
      url: `${SITE_URL}/`,
      lastModified: LAST_MODIFIED,
      changeFrequency: "weekly",
      priority: 1,
    },
    {
      url: `${SITE_URL}/kak-ustroen-razbor`,
      lastModified: LAST_MODIFIED,
      changeFrequency: "monthly",
      priority: 0.9,
    },
  ];

  for (const hub of Object.values(HUB_PAGES)) {
    entries.push({
      url: `${SITE_URL}${hub.path}`,
      lastModified: new Date(hub.updatedAt),
      changeFrequency: "weekly",
      priority: 0.9,
    });
  }

  for (const page of ALL_COMMERCIAL_PAGES) {
    entries.push({
      url: `${SITE_URL}${page.path}`,
      lastModified: new Date(page.updatedAt),
      changeFrequency: "weekly",
      priority: 0.9,
    });
  }

  for (const page of [...HAIRCUT_PAGES, ...ALL_COLORING_PAGES, ...ALL_BLOG_PAGES]) {
    entries.push({
      url: `${SITE_URL}${page.path}`,
      lastModified: new Date(page.updatedAt),
      changeFrequency: "monthly",
      priority: 0.8,
    });
  }

  for (const [path, priority] of LEGAL_PAGES) {
    entries.push({
      url: `${SITE_URL}${path}`,
      lastModified: LAST_MODIFIED,
      changeFrequency: "yearly",
      priority,
    });
  }

  return entries;
}
