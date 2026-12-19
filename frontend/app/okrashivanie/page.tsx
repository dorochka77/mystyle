import { HubPageView } from "@/features/seo/components/HubPageView";
import { buildHubMetadata } from "@/features/seo/metadata";
import { ALL_COLORING_PAGES, ALL_COMMERCIAL_PAGES, HUB_PAGES } from "@/features/seo/registry";

export const metadata = buildHubMetadata(HUB_PAGES.okrashivanie);

export default function OkrashivanieHubPage() {
  return (
    <HubPageView
      hub={HUB_PAGES.okrashivanie}
      pages={ALL_COLORING_PAGES}
      commercialPages={ALL_COMMERCIAL_PAGES}
    />
  );
}
