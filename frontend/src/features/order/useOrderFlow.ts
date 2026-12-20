"use client";

import { useEffect, useRef, useState } from "react";
import type { Product } from "@/features/catalog/api";
import { trackFunnelStep } from "@/features/analytics/FunnelBeacon";
import {
  fieldValue,
  validField,
  validPhotos,
  type PhotoValues,
} from "@/features/order/product-fields";
import {
  getFreePreview,
  limitMessage,
  startFreePreview,
  type FreePreview,
} from "@/features/order/free-preview";
import { resolvePromoFromPage, savePromoCode } from "@/features/order/promo";
import { EMAIL_RE, getMe, type Me } from "@/features/auth/auth";
import { checkPromo, createOrder, nav, safeRedirect } from "@/features/order/orders";

export type Step = 1 | 2 | 3;

const POLL_MS = 1500;
const MAX_POLL_ATTEMPTS = 150;
const MAX_POLL_ERRORS = 5;
const RAZBOR_FLOW_STORAGE_KEY = "mfs_razbor_flow_v1";

type SavedRazborFlow = {
  photoInputs: PhotoValues;
  step: Step;
};

function readSavedFlow(): SavedRazborFlow | null {
  try {
    const raw = window.sessionStorage.getItem(RAZBOR_FLOW_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<SavedRazborFlow> | null;
    if (!parsed || typeof parsed !== "object" || !parsed.photoInputs) return null;
    const step = parsed.step === 1 || parsed.step === 2 || parsed.step === 3 ? parsed.step : 2;
    const hasPhoto = Object.values(parsed.photoInputs).some(
      (ids) => Array.isArray(ids) && ids.some((id) => typeof id === "string" && id.length > 0),
    );
    if (!hasPhoto) return null;
    return { photoInputs: parsed.photoInputs, step };
  } catch {
    return null;
  }
}

function writeSavedFlow(flow: SavedRazborFlow): void {
  try {
    window.sessionStorage.setItem(RAZBOR_FLOW_STORAGE_KEY, JSON.stringify(flow));
  } catch {
    // Приватный режим или переполненное хранилище — просто работаем без сохранения.
  }
}

function clearSavedFlow(): void {
  try {
    window.sessionStorage.removeItem(RAZBOR_FLOW_STORAGE_KEY);
  } catch {
    // ignore
  }
}

function hasPreviewText(data: FreePreview | null): boolean {
  const r = data?.result;
  return Boolean(r && (r.face_shape_name || r.color_type_name));
}

function isFatalHttpStatus(status?: number): boolean {
  return status === 401 || status === 403 || status === 404;
}

/**
 * Логика оформления заказа без вёрстки: фото, бесплатный мини-разбор, промокод, вход и оплата.
 * Экран (ProductFlow) только показывает это состояние и вызывает действия.
 */
export function useOrderFlow(product: Product) {
  const razbor = product.slug === "razbor";
  const free = product.free === true;
  const hasPreviewStep = razbor && !free;
  const payStep: Step = hasPreviewStep ? 3 : 2;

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

  // Бесплатный мини-разбор (только для razbor).
  const [preview, setPreview] = useState<FreePreview | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewNotice, setPreviewNotice] = useState<string | null>(null);
  const payStepTracked = useRef(false);
  const flowHydrated = useRef(false);

  // Восстановление фото и шага после перезагрузки страницы или возврата с платёжки.
  useEffect(() => {
    if (!hasPreviewStep) {
      flowHydrated.current = true;
      return;
    }
    const saved = readSavedFlow();
    if (saved) {
      setPhotoInputs(saved.photoInputs);
      setStep(saved.step);
    }
    flowHydrated.current = true;
  }, [hasPreviewStep]);

  // Синхронизация фото и шага в sessionStorage.
  useEffect(() => {
    if (!hasPreviewStep || !flowHydrated.current) return;
    if (photo?.id) {
      writeSavedFlow({ photoInputs, step });
    } else {
      clearSavedFlow();
    }
  }, [hasPreviewStep, photo?.id, photoInputs, step]);

  // Автоприменение промокода из ?promo=... или sessionStorage.
  useEffect(() => {
    if (!razbor) return;
    const saved = resolvePromoFromPage();
    if (!saved) return;
    let live = true;
    setPromoInput(saved);
    setPromoBusy(true);
    void checkPromo(saved).then((res) => {
      if (!live) return;
      setPromoBusy(false);
      if (res.ok) {
        setPromoCode(res.data.code);
        setPromoPrice(res.data.price_rub);
        setPromoInput(res.data.code);
        savePromoCode(res.data.code);
      }
    });
    return () => {
      live = false;
    };
  }, [razbor]);

  // Загружаем текущего пользователя на шаге оплаты.
  useEffect(() => {
    if (step !== payStep || me !== undefined) return;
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
  }, [step, payStep, me]);

  // Событие воронки: открытие шага оплаты.
  useEffect(() => {
    if (step !== payStep || payStepTracked.current) return;
    payStepTracked.current = true;
    void trackFunnelStep("pay_step_opened");
  }, [step, payStep]);

  // Запуск и опрос бесплатного мини-разбора при появлении проверенного фото.
  useEffect(() => {
    if (!hasPreviewStep) return;
    const photoId = photo?.id;
    if (!photoId) {
      setPreview(null);
      setPreviewLoading(false);
      setPreviewNotice(null);
      return;
    }
    let live = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let attempts = 0;
    let consecutiveErrors = 0;
    let latestPreview: FreePreview | null = null;

    const finishWithFallback = (notice: string, errorCode: string) => {
      setPreviewLoading(false);
      if (latestPreview && hasPreviewText(latestPreview)) {
        // Текст и палитра уже показаны — оставляем их на экране, просто завершаем ожидание фото.
        setPreview({ ...latestPreview, status: "succeeded" });
        setPreviewNotice(null);
        return;
      }
      setPreview({
        id: latestPreview?.id ?? "",
        photo_id: photoId,
        status: "failed",
        limit_reason: null,
        error_code: errorCode,
        result: null,
      });
      setPreviewNotice(notice);
      setStep(3);
    };

    const schedulePoll = () => {
      if (attempts >= MAX_POLL_ATTEMPTS) {
        finishWithFallback(
          "Мини-разбор готовится дольше обычного. Вы можете сразу открыть полный разбор на 8 образов и PDF на A4.",
          "poll_timeout",
        );
        return;
      }
      attempts += 1;
      timer = setTimeout(() => {
        void getFreePreview(photoId).then((poll) => {
          if (!live) return;
          if (poll.ok) {
            consecutiveErrors = 0;
            handleState(poll.data);
            return;
          }
          if (isFatalHttpStatus(poll.status)) {
            if (poll.status === 404 && !hasPreviewText(latestPreview)) {
              clearSavedFlow();
              setPhotoInputs({});
              setPreview(null);
              setPreviewLoading(false);
              setPreviewNotice(null);
              setStep(1);
              return;
            }
            finishWithFallback(limitMessage(null), "poll_fatal");
            return;
          }
          consecutiveErrors += 1;
          if (consecutiveErrors >= MAX_POLL_ERRORS) {
            finishWithFallback(limitMessage(null), "poll_network");
            return;
          }
          schedulePoll();
        });
      }, POLL_MS);
    };

    const handleState = (data: FreePreview) => {
      if (!live) return;
      latestPreview = data;
      setPreview(data);
      if (data.status === "queued" || data.status === "running") {
        setPreviewLoading(true);
        schedulePoll();
        return;
      }
      setPreviewLoading(false);
      if (data.status === "limited") {
        setPreviewNotice(limitMessage(data.limit_reason));
        setStep(3);
      } else if (data.status === "failed") {
        setPreviewNotice(limitMessage(null));
        setStep(3);
      } else {
        setPreviewNotice(null);
      }
    };

    setPreviewLoading(true);
    setPreviewNotice(null);
    void startFreePreview(photoId).then((res) => {
      if (!live) return;
      if (!res.ok) {
        // Фото из sessionStorage протухло или удалено на сервере — спокойно возвращаем на шаг 1.
        if (isFatalHttpStatus(res.status) || res.code === "photo_not_found") {
          clearSavedFlow();
          setPhotoInputs({});
          setPreview(null);
          setPreviewLoading(false);
          setPreviewNotice(null);
          setStep(1);
          return;
        }
        finishWithFallback(limitMessage(null), "start_failed");
        return;
      }
      handleState(res.data);
    });

    return () => {
      live = false;
      if (timer) clearTimeout(timer);
    };
  }, [hasPreviewStep, photo?.id]);

  function openPayFromPreview() {
    void trackFunnelStep("free_preview_to_pay");
    setStep(3);
  }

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
        void trackFunnelStep("checkout_validation_error", "promo_invalid");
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
        void trackFunnelStep("checkout_validation_error", "email_invalid");
        return;
      }
      if (!privacy) {
        setBusy(false);
        setError("Отметьте, что принимаете политику конфиденциальности.");
        void trackFunnelStep("checkout_validation_error", "privacy_missing");
        return;
      }
      if (!pdConsent) {
        setBusy(false);
        setError("Отметьте согласие на обработку персональных данных.");
        void trackFunnelStep("checkout_validation_error", "pd_consent_missing");
        return;
      }
    }
    void trackFunnelStep("pay_button_clicked");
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
      void trackFunnelStep("checkout_validation_error", "promo_invalid");
      return;
    }
    setPromoCode(res.data.code);
    setPromoPrice(res.data.price_rub);
    setPromoInput(res.data.code);
    savePromoCode(res.data.code);
  }

  function changePromo(value: string) {
    if (promoCode) return;
    setPromoInput(value);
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
    payStep,
    hasPreviewStep,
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
    preview,
    previewLoading,
    previewNotice,
    openPayFromPreview,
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
