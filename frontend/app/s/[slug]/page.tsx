import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ProductFlow } from "@/features/order/ProductFlow";
import { fetchProduct } from "@/features/catalog/api";
import { Logo } from "@/shared/ui/Logo";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Загрузить фото для разбора — MyFace Style",
  robots: { index: false, follow: false },
};

export default async function ProductPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const product = await fetchProduct(slug);
  if (product === null) notFound();

  if (product === "error") {
    return (
      <div className="mx-auto max-w-purchase px-page-gutter py-10">
        <a href="/" className="text-control"><Logo /></a>
        <p className="mt-8 text-muted">
          Не получилось открыть страницу заказа. Обновите страницу.
        </p>
      </div>
    );
  }
  return <ProductFlow product={product} />;
}
