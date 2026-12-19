import { notFound } from "next/navigation";
import { SeoPageView } from "@/features/seo/components/SeoPageView";
import { buildSeoMetadata } from "@/features/seo/metadata";
import { getCommercialBySlug, resolveRelatedPages } from "@/features/seo/registry";

const page = getCommercialBySlug("primerka-cveta-volos");

export const metadata = page ? buildSeoMetadata(page) : {};

export default function PrimerkaCvetaVolosPage() {
  if (!page) notFound();
  return <SeoPageView page={page} relatedPages={resolveRelatedPages(page)} />;
}
