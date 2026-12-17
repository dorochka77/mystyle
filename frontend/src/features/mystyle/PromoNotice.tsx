"use client";

import { useEffect, useState } from "react";
import { checkPromo } from "@/features/order/orders";
import { resolvePromoFromPage } from "@/features/order/promo";

type AppliedPromo = { code: string; price_rub: number; base_price_rub: number };

/** Показывает применённый по ссылке (?promo=...) промокод прямо на первом экране. */
export function PromoNotice() {
  const [promo, setPromo] = useState<AppliedPromo | null>(null);

  useEffect(() => {
    const code = resolvePromoFromPage();
    if (!code) return;
    let live = true;
    void checkPromo(code).then((res) => {
      if (live && res.ok) setPromo(res.data);
    });
    return () => {
      live = false;
    };
  }, []);

  if (!promo) return null;

  return (
    <div
      role="status"
      className="mt-4 inline-flex flex-wrap items-center gap-2 rounded-card border-heavy border-ink bg-mint px-4 py-2 text-sm font-bold shadow-pop"
    >
      <span>Промокод {promo.code} применён:</span>
      <span>
        полный разбор <s className="mr-1 font-medium opacity-70">{promo.base_price_rub} ₽</s>
        {promo.price_rub} ₽
      </span>
    </div>
  );
}
