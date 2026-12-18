"use client";

import { useEffect } from "react";
import { promoFromSearch, savePromoCode } from "@/features/order/promo";

/** Запоминает промокод из ?promo=CODE в sessionStorage, не мешая ?ref=slug. */
export function PromoBeacon() {
  useEffect(() => {
    const code = promoFromSearch(window.location.search);
    if (code) savePromoCode(code);
  }, []);
  return null;
}
