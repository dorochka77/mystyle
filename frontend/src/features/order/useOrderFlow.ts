"use client";

import { useEffect, useState } from "react";
import type { Product } from "@/features/catalog/api";
import {
  fieldValue,
  validField,
  validPhotos,
  type PhotoValues,
} from "@/features/order/product-fields";
import { EMAIL_RE, getMe, type Me } from "@/features/auth/auth";
import { checkPromo, createOrder, nav, safeRedirect } from "@/features/order/orders";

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
  const basePrice = product.price_rub;
  const [promoInput, setPromoInput] = useState("");
  const [promoCode, setPromoCode] = useState<string | null>(null);
  const [promoPrice, setPromoPrice] = useState<number | null>(null);
  const [promoBusy, setPromoBusy] = useState(false);
  const [promoError, setPromoError] = useState<string | null>(null);
  const price = promoPrice ?? basePrice;
  // undefined — ещё не знаем, null — не вошёл.
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [email, setEmail] = useState("");
  const [emailTouched, setEmailTouched] = useState(false);
  const [privacy, setPrivacy] = useState(false);
  const [pdConsent, setPdConsent] = useState(false);

  useEffect(() => {
    if (step !== 2 || me !== undefined) return;
    let live = true;
    void getMe().then((r) => {
      if (live) {
        setMe(r.ok ? r.data : null);
        if (r.ok && r.data.email) setEmail((current) => current || r.data.email);
      }
    });
    return () => {
      live = false;
    };
  }, [step, me]);

  async function pay() {
    if (fieldsMissing || busy) return;
    setBusy(true);
    setError(null);
    let code = promoCode;
    const typed = promoInput.trim();
    if (product.slug === "razbor" && typed && !code) {
      const checked = await checkPromo(typed);
      if (!checked.ok) {
        setBusy(false);
        setPromoError(checked.message);
        setError(checked.message);
        return;
      }
      code = checked.data.code;
      setPromoCode(checked.data.code);
      setPromoPrice(checked.data.price_rub);
      setPromoInput(checked.data.code);
    }
    const cleanEmail = email.trim();
    if (product.slug === "razbor") {
      if (!EMAIL_RE.test(cleanEmail)) {
        setBusy(false);
        setEmailTouched(true);
        setError("Проверьте адрес почты.");
        return;
      }
      if (!privacy) {
        setBusy(false);
        setError("Отметьте, что принимаете политику конфиденциальности.");
        return;
      }
      if (!pdConsent) {
        setBusy(false);
        setError("Отметьте согласие на обработку персональных данных.");
        return;
      }
    }
    const res = await createOrder({
      photo_inputs: photoInputs,
      product_slug: product.slug,
      ...(Object.keys(filled).length ? { inputs: filled } : {}),
      ...(code ? { promo_code: code } : {}),
      ...(product.slug === "razbor"
        ? { email: cleanEmail, privacy, pd_consent: pdConsent }
        : {}),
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

  async function applyPromo() {
    const code = promoInput.trim();
    if (!code || promoBusy) return;
    setPromoBusy(true);
    setPromoError(null);
    const res = await checkPromo(code);
    setPromoBusy(false);
    if (!res.ok) {
      setPromoCode(null);
      setPromoPrice(null);
      setPromoError(res.message);
      return;
    }
    setPromoCode(res.data.code);
    setPromoPrice(res.data.price_rub);
    setPromoInput(res.data.code);
  }

  function changePromo(value: string) {
    setPromoInput(value);
    setPromoError(null);
    if (promoCode && value.trim().toUpperCase() !== promoCode) {
      setPromoCode(null);
      setPromoPrice(null);
    }
  }

  function clearPromo() {
    setPromoInput("");
    setPromoCode(null);
    setPromoPrice(null);
    setPromoError(null);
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
    basePrice,
    promoInput,
    promoCode,
    promoBusy,
    promoError,
    changePromo,
    applyPromo,
    clearPromo,
    me,
    email,
    setEmail,
    emailTouched,
    setEmailTouched,
    privacy,
    setPrivacy,
    pdConsent,
    setPdConsent,
    pay,
    canOpen,
  };
}
