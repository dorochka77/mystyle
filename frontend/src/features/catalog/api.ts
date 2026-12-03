import type { Schemas } from "@/shared/api/contract";
import { api } from "@/shared/api/public-api";
import type { ProductInput } from "@/features/order/product-fields";

/** Сценарий на витрине: поля из контракта, формы полей — общий тип конструктора. */
export type Product = Omit<Schemas["ProductOut"], "fields" | "kind" | "free"> & {
  kind?: Schemas["ProductOut"]["kind"];
  free?: boolean;
} & {
  fields?: ProductInput[];
};

/** Адрес API для запросов с сервера Next.js. В Docker это внутренний адрес сервиса api. */
const API_URL = process.env.VG_API_INTERNAL_URL ?? "http://localhost:8000";
const SERVER = { base: API_URL, init: { cache: "no-store" } as RequestInit };

export async function fetchProducts(): Promise<Product[] | null> {
  const r = await api("get", "/api/products", SERVER);
  return r.ok ? (r.data as Product[]) : null;
}

export async function fetchProduct(
  slug: string,
): Promise<Product | null | "error"> {
  const r = await api("get", "/api/products/{slug}", { ...SERVER, path: { slug } });
  if (r.ok) return r.data as Product;
  return r.status === 404 || r.status === 422 ? null : "error";
}
