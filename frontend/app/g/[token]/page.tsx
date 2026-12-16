import type { Metadata } from "next";
import { SharedRazbor } from "@/features/order/SharedRazbor";

export const metadata: Metadata = {
  title: "Разбор — MyFace Style",
  robots: { index: false, follow: false },
};

export const dynamic = "force-dynamic";

export default async function SharedRazborPage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  return <SharedRazbor token={token} />;
}
