import type { AdminProduct, StudioRun } from "@/features/admin/admin";

/** Генерация ещё идёт: в очереди, отправляется, проверяется у провайдера или рендерится. */
export const ACTIVE = ["queued", "submitting", "submission_unknown", "running"];
export const isActive = (r: StudioRun) => ACTIVE.includes(r.status);

/** Четыре статуса раздела «Видео» — и только они. */
export type ProductStatus = "active" | "inactive" | "generating" | "error";
export const PRODUCT_STATUS: Record<ProductStatus, { label: string; tone: "success" | "muted" | "warning" | "danger" }> = {
  active: { label: "Активен", tone: "success" },
  inactive: { label: "Выключен", tone: "muted" },
  generating: { label: "Генерация", tone: "warning" },
  error: { label: "Ошибка", tone: "danger" },
};

export type ProductRow =
  | { kind: "product"; key: string; status: ProductStatus; product: AdminProduct; cost: number | null }
  | { kind: "run"; key: string; status: ProductStatus; run: StudioRun };

/** Расход на генерацию видео, если провайдер его сообщил. */
export function productCost(s: AdminProduct, runs: readonly StudioRun[]): number | null {
  const spent = runs.filter((r) => r.product_id === s.id).reduce((sum, r) => sum + r.cost_rub, 0);
  return spent > 0 ? spent : null;
}

/**
 * Строки «Видео»: готовые видео плюс генерации, которые ещё не стали видео.
 * Идущая генерация — «Генерация». Сбой показываем, пока у шаблона нет ни новой попытки,
 * ни удачи: последняя попытка шаблона и шаблон ещё жив.
 */
export function productRows(products: readonly AdminProduct[], runs: readonly StudioRun[]): ProductRow[] {
  const latest = new Map<number, StudioRun>();
  for (const r of runs) {
    if (r.template_id === null) continue;
    const seen = latest.get(r.template_id);
    if (!seen || seen.created_at < r.created_at) latest.set(r.template_id, r);
  }
  const pending: ProductRow[] = runs
    .filter((r) => r.product_id === null)
    .flatMap((r): ProductRow[] => {
      if (isActive(r)) return [{ kind: "run", key: `run-${r.id}`, status: "generating", run: r }];
      if (r.status === "succeeded") return [];
      if (r.template_id === null || latest.get(r.template_id)?.id !== r.id) return [];
      return [{ kind: "run", key: `run-${r.id}`, status: "error", run: r }];
    })
    .sort((a, b) => (a.kind === "run" && b.kind === "run" ? b.run.created_at.localeCompare(a.run.created_at) : 0));
  const ready: ProductRow[] = products.map((s) => ({
    kind: "product",
    key: `product-${s.id}`,
    status: s.is_active ? "active" : "inactive",
    product: s,
    cost: productCost(s, runs),
  }));
  return [...pending, ...ready];
}

/** Понятное объяснение сбоя вместо технического кода. */
export function runProblem(r: StudioRun): string {
  if (r.status === "needs_review")
    return "Провайдер не подтвердил результат (сбой связи или поменялись настройки модели). Деньги могли списаться — проверьте расход у провайдера. Шаблон цел, можно запустить снова.";
  return "Генерация не удалась. Шаблон цел: откройте его, поправьте и запустите снова.";
}
