import type { Metadata } from "next";
import { OrderStatus } from "@/features/order/OrderStatus";

export const metadata: Metadata = { title: "Заказ — MyFace Style", robots: { index: false, follow: false } };

export const dynamic = "force-dynamic";

export default async function OrderPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <OrderStatus id={id} />;
}
