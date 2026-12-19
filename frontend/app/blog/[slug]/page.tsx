import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { SeoPageView } from "@/features/seo/components/SeoPageView";
import { buildSeoMetadata } from "@/features/seo/metadata";
import { ALL_BLOG_PAGES, getBlogBySlug, resolveRelatedPages } from "@/features/seo/registry";

export function generateStaticParams() {
  return ALL_BLOG_PAGES.map((page) => ({ slug: page.slug }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const page = getBlogBySlug(slug);
  if (!page) return {};
  return buildSeoMetadata(page);
}

export default async function BlogArticlePage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const page = getBlogBySlug(slug);
  if (!page) notFound();
  return <SeoPageView page={page} relatedPages={resolveRelatedPages(page)} />;
}
