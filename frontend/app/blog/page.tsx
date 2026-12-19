import { HubPageView } from "@/features/seo/components/HubPageView";
import { buildHubMetadata } from "@/features/seo/metadata";
import { ALL_BLOG_PAGES, ALL_COMMERCIAL_PAGES, HUB_PAGES } from "@/features/seo/registry";

export const metadata = buildHubMetadata(HUB_PAGES.blog);

export default function BlogHubPage() {
  return (
    <HubPageView
      hub={HUB_PAGES.blog}
      pages={ALL_BLOG_PAGES}
      commercialPages={ALL_COMMERCIAL_PAGES}
    />
  );
}
