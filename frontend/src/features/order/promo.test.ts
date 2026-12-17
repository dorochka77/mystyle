import { beforeEach, expect, test } from "vitest";
import {
  loadSavedPromoCode,
  promoFromSearch,
  savePromoCode,
} from "@/features/order/promo";
import { refFromSearch } from "@/features/analytics/RefBeacon";

beforeEach(() => {
  window.sessionStorage.clear();
});

test("извлекает и нормализует промокод из URL, не конфликтуя с ref", () => {
  const qs = "?ref=blogger-1&promo=winter27&utm_source=tg";
  expect(promoFromSearch(qs)).toBe("WINTER27");
  expect(refFromSearch(qs)).toBe("blogger-1");
  expect(promoFromSearch("?promo=bad code!")).toBeNull();
  expect(promoFromSearch("")).toBeNull();
});

test("сохраняет и очищает промокод в sessionStorage", () => {
  savePromoCode("WINTER27");
  expect(loadSavedPromoCode()).toBe("WINTER27");
  savePromoCode(null);
  expect(loadSavedPromoCode()).toBeNull();
});
