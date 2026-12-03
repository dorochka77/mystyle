import { OrderStatus } from "@/features/order/OrderStatus";

export const dynamic = "force-dynamic";

export default async function OrderPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <OrderStatus id={id} />;
}
