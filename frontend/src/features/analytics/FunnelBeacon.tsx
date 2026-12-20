"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

import { csrfHeaders } from "@/shared/api/csrf";

const UPLOAD_PATH = "/s/razbor";

export type PublicFunnelStep =
  | "site"
  | "upload_page"
  | "pay_step_opened"
  | "pay_button_clicked"
  | "free_preview_image_viewed"
  | "free_preview_to_pay"
  | "checkout_validation_error";

export type CheckoutValidationReason =
  | "email_invalid"
  | "privacy_missing"
  | "pd_consent_missing"
  | "promo_invalid";

export async function trackFunnelStep(step: PublicFunnelStep, reason?: string) {
  try {
    await fetch("/api/funnel", {
      method: "POST",
      credentials: "same-origin",
      headers: { "content-type": "application/json", ...csrfHeaders() },
      body: JSON.stringify(reason ? { step, reason } : { step }),
      keepalive: true,
    });
  } catch {
    // Счётчик не должен мешать странице.
  }
}

/** Считает уникальных посетителей для админки. Админку саму не считает. */
export function FunnelBeacon() {
  const path = usePathname();

  useEffect(() => {
    if (!path || path.startsWith("/admin")) return;
    const upload = path === UPLOAD_PATH || path.startsWith(`${UPLOAD_PATH}/`);
    void (async () => {
      await trackFunnelStep("site");
      if (upload) await trackFunnelStep("upload_page");
    })();
  }, [path]);

  return null;
}
