import type { Metadata } from "next";
import { SharedVideoView } from "@/features/share/SharedVideoView";

export const dynamic = "force-dynamic";

// Ссылка личная: поисковикам её не показываем.
export const metadata: Metadata = {
  title: "Видеоролик — myfacevideo",
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default async function SharedVideoPage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  return <SharedVideoView token={token} />;
}
