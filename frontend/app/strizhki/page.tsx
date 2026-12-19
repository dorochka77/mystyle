import { HubPageView } from "@/features/seo/components/HubPageView";
import { buildHubMetadata } from "@/features/seo/metadata";
import { ALL_COMMERCIAL_PAGES, HAIRCUT_PAGES, HUB_PAGES } from "@/features/seo/registry";

export const metadata = buildHubMetadata(HUB_PAGES.strizhki);

export default function StrizhkiHubPage() {
  return (
    <HubPageView
      hub={HUB_PAGES.strizhki}
      pages={HAIRCUT_PAGES}
      commercialPages={ALL_COMMERCIAL_PAGES}
    />
  );
}
