import type { MetadataRoute } from "next";
import { SITE_URL } from "@/shared/seo";

const PAGES: [string, number][] = [
  ["/", 1],
  ["/offer", 0.3],
  ["/privacy", 0.2],
  ["/consent", 0.2],
  ["/cookies", 0.2],
  ["/requisites", 0.2],
];

export default function sitemap(): MetadataRoute.Sitemap {
  return PAGES.map(([path, priority]) => ({
    url: `${SITE_URL}${path}`,
    changeFrequency: path === "/" ? "weekly" : "yearly",
    priority,
  }));
}
