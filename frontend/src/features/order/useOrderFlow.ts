"use client";

import { useEffect, useState } from "react";
import type { Product } from "@/features/catalog/api";
import {
  fieldValue,
  validField,
  validPhotos,
  type PhotoValues,
} from "@/features/order/product-fields";
import { getMe, type Me } from "@/features/auth/auth";
import { createOrder, nav, safeRedirect } from "@/features/order/orders";

export type Step = 1 | 2;

/**
 * Логика оформления заказа без вёрстки: фото, подарок, вход и оплата.
 * Экран (ProductFlow) только показывает это состояние и вызывает действия.
 */
export function useOrderFlow(product: Product) {
  const [step, setStep] = useState<Step>(1);
  const [photoInputs, setPhotoInputs] = useState<PhotoValues>({});
  const firstPhoto = Object.values(photoInputs).flat()[0];
  const photo = firstPhoto ? { id: firstPhoto } : null;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const fields = product.fields ?? [];
  const fieldsMissing =
    fields.some(
      (field) =>
        field.type !== "photo" && !validField(field, fieldValue(field, inputs)),
    ) || !validPhotos(fields, photoInputs);
  // Передаём и явно очищенные необязательные поля: сервер не должен вернуть default вместо "".
  const filled = Object.fromEntries(
    fields
      .filter((field) => field.type !== "photo")
      .map((field) => [field.key, fieldValue(field, inputs).trim()]),
  );
  const price = product.price_rub;
  // undefined — ещё не знаем, null — не вошёл.
  const [me, setMe] = useState<Me | null | undefined>(undefined);

  useEffect(() => {
    if (step !== 2 || me !== undefined) return;
    let live = true;
    void getMe().then((r) => {
      if (live) setMe(r.ok ? r.data : null);
    });
    return () => {
      live = false;
    };
  }, [step, me]);

  async function pay() {
    if (fieldsMissing || busy) return;
    setBusy(true);
    setError(null);
    const res = await createOrder({
      photo_inputs: photoInputs,
      product_slug: product.slug,
      ...(Object.keys(filled).length ? { inputs: filled } : {}),
    });
    const url = res.ok
      ? safeRedirect(res.data.payment?.confirmation_url)
      : null;
    if (res.ok && res.data.status !== "awaiting_payment") {
      nav.go(`/orders/${res.data.id}`);
      return;
    }
    if (url) {
      nav.go(url);
      return;
    }
    setBusy(false);
    if (
      !res.ok &&
      (res.code === "login_required" || res.code === "csrf_failed")
    ) {
      setMe(null);
    }
    setError(
      res.ok
        ? "Не получилось открыть оплату. Попробуйте ещё раз."
        : res.message,
    );
  }

  const canOpen = (s: Step) => s === 1 || !fieldsMissing;

  function onLoggedIn(m: Me) {
    setMe(m);
    setError(null);
  }

  return {
    inputs,
    setInputs,
    fieldsMissing,
    onLoggedIn,
    step,
    setStep,
    photo,
    photoInputs,
    setPhotoInputs,
    setBusy,
    busy,
    error,
    price,
    me,
    pay,
    canOpen,
  };
}
