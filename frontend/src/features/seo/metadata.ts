import type { Metadata } from "next";
import { SITE_NAME } from "@/shared/seo";
import type { HubPageData, SeoPageData } from "./types";

export function buildSeoMetadata(page: SeoPageData): Metadata {
  return {
    title: page.title,
    description: page.description,
    alternates: { canonical: page.path },
    openGraph: {
      type: page.schemaType === "Article" ? "article" : "website",
      locale: "ru_RU",
      url: page.path,
      siteName: SITE_NAME,
      title: page.title,
      description: page.description,
      images: [{ url: "/og.png", width: 1200, height: 630, alt: page.h1 }],
    },
    twitter: {
      card: "summary_large_image",
      title: page.title,
      description: page.description,
      images: ["/og.png"],
    },
  };
}

export function buildHubMetadata(hub: HubPageData): Metadata {
  return {
    title: hub.title,
    description: hub.description,
    alternates: { canonical: hub.path },
    openGraph: {
      type: "website",
      locale: "ru_RU",
      url: hub.path,
      siteName: SITE_NAME,
      title: hub.title,
      description: hub.description,
      images: [{ url: "/og.png", width: 1200, height: 630, alt: hub.h1 }],
    },
    twitter: {
      card: "summary_large_image",
      title: hub.title,
      description: hub.description,
      images: ["/og.png"],
    },
  };
}
