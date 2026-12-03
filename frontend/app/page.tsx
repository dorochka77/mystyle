import { HomeView } from "@/features/catalog/HomeView";
import { fetchProducts } from "@/features/catalog/api";

export const dynamic = "force-dynamic";

export default async function Home() {
  return <HomeView products={await fetchProducts()} />;
}
