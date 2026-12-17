/** Автоподстановка промокода из URL (?promo=WINTER27) через sessionStorage. */

export const PROMO_STORAGE_KEY = "vg_promo_code";
const PROMO_RE = /^[A-Z0-9][A-Z0-9-]{1,31}$/;

export function normalizePromo(raw: string | null | undefined): string | null {
  const clean = raw?.trim().toUpperCase() ?? "";
  return PROMO_RE.test(clean) ? clean : null;
}

export function promoFromSearch(search: string): string | null {
  return normalizePromo(new URLSearchParams(search).get("promo"));
}

export function savePromoCode(code: string | null): void {
  try {
    if (typeof window === "undefined" || !window.sessionStorage) return;
    if (code) {
      window.sessionStorage.setItem(PROMO_STORAGE_KEY, code);
    } else {
      window.sessionStorage.removeItem(PROMO_STORAGE_KEY);
    }
  } catch {
    // Приватный режим или отключённый storage не должны ломать страницу.
  }
}

export function loadSavedPromoCode(): string | null {
  try {
    if (typeof window === "undefined" || !window.sessionStorage) return null;
    return normalizePromo(window.sessionStorage.getItem(PROMO_STORAGE_KEY));
  } catch {
    return null;
  }
}

export function resolvePromoFromPage(): string | null {
  if (typeof window === "undefined") return null;
  const fromUrl = promoFromSearch(window.location.search);
  if (fromUrl) {
    savePromoCode(fromUrl);
    return fromUrl;
  }
  return loadSavedPromoCode();
}
