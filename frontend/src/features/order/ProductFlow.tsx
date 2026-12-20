"use client";
import { useState } from "react";
import { ResultMedia, wordsFor } from "@/shared/ui/ResultMedia";

import type { Product } from "@/features/catalog/api";
import { FreePreviewCard } from "@/features/order/FreePreviewCard";
import { photoFrameUrl } from "@/features/order/photos";
import { useOrderFlow, type Step } from "@/features/order/useOrderFlow";
import { LoginForm } from "@/features/auth/LoginForm";
import { ProductInputs } from "@/features/order/ProductInputs";
import { compactOutlineButton, consumerInput, cx, primaryButton, strongLink } from "@/shared/ui/styles";
import { ErrorText } from "@/shared/ui/ErrorText";
import { KindPill } from "@/shared/ui/KindPill";
import { SiteHeader } from "@/features/site/SiteMenu";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const DOMAIN_TYPOS: Record<string, string> = {
  "gmial.com": "gmail.com",
  "gmal.com": "gmail.com",
  "gmail.ru": "gmail.com",
  "gmail.con": "gmail.com",
  "gmail.co": "gmail.com",
  "yandex.com": "yandex.ru",
  "yande.ru": "yandex.ru",
  "yndex.ru": "yandex.ru",
  "mail.com": "mail.ru",
  "mai.ru": "mail.ru",
  "mal.ru": "mail.ru",
};

function emailHint(email: string, touched: boolean): string | null {
  const clean = email.trim().toLowerCase();
  if (!touched || clean === "") return null;
  if (!EMAIL_RE.test(clean)) return "Проверьте адрес почты.";
  const domain = clean.split("@")[1] ?? "";
  const fixed = DOMAIN_TYPOS[domain];
  if (fixed) return `Похоже, в адресе опечатка. Возможно, имелось в виду ${fixed}.`;
  return null;
}

const RAZBOR_SLUG = "razbor";

const RAZBOR_TITLES: Record<Step, string> = {
  1: "Ваше фото",
  2: "Мини-разбор",
  3: "Оплата",
};

const TITLES: Record<Step, string> = {
  1: "Ваши данные",
  2: "Создание видео",
  3: "Оплата",
};

/**
 * Экран заказа: для разбора — 3 шага (фото → мини-разбор → оплата),
 * для видео — прежние 2 шага (данные → оплата).
 */
export function ProductFlow({ product }: { product: Product }) {
  const {
    inputs,
    setInputs,
    fieldsMissing,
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
    onLoggedIn,
    emailTouched,
    setEmailTouched,
    privacy,
    setPrivacy,
    pdConsent,
    setPdConsent,
    pay,
    canOpen,
  } = useOrderFlow(product);
  const w = wordsFor(product.kind);
  const [promoExpanded, setPromoExpanded] = useState(false);
  const hasUrlPromo =
    typeof window !== "undefined" &&
    Boolean(new URLSearchParams(window.location.search).get("promo")?.trim());
  const promoOpen =
    promoExpanded ||
    hasUrlPromo ||
    Boolean(promoCode) ||
    Boolean(promoInput.trim()) ||
    Boolean(promoError);
  const razbor = product.slug === RAZBOR_SLUG;
  const titles = razbor ? RAZBOR_TITLES : TITLES;
  // Пробный режим: без входа и оплаты, остаётся один шаг с фото.
  const free = product.free === true;
  const steps: Step[] = free ? [1] : hasPreviewStep ? [1, 2, 3] : [1, 2];
  // Лимит или сбой мини-разбора: шаг 2 не готов, открывать его незачем.
  const previewUnavailable =
    preview?.status === "limited" || preview?.status === "failed";

  return (
    <div className="flex min-h-dvh flex-col">
      <div className="mx-auto w-full max-w-checkout flex-1 px-5 pb-10">
        <SiteHeader className="py-4" account />
        <main>
        <p className="eyebrow">
          {free ? (
            "Ваш заказ"
          ) : (
            <span className="text-muted" aria-live="polite">Шаг {step} из {steps.length}</span>
          )}
        </p>
        <div className="mt-1.5 flex flex-wrap items-baseline gap-2">
          <h1 className="font-display text-title leading-heading">{product.title}</h1>
          {!razbor && <KindPill kind={product.kind} />}
        </div>
        {!razbor && (
          <figure className="mx-auto mt-5 w-preview max-w-preview">
            <ResultMedia
              kind={product.kind}
              label={w("Пример видео")}
              src={product.example_url}
              poster={product.poster_url}
              autoPlay
              className="aspect-portrait w-full"
            />
            <figcaption className="mt-2 text-center text-sm text-muted">
              {w("Пример видео")}
            </figcaption>
          </figure>
        )}
        {razbor && (
          <p className="mt-3 text-sm text-muted">
            Одно фото, где лицо крупно и целиком в кадре. Без фильтров, очков и кепки, в кадре только вы.
          </p>
        )}

        <ol className="mt-5 divide-y-2 divide-ink border-y-2 border-ink">
          {steps.map((s) => {
            const open = step === s;
            const unavailable = hasPreviewStep && s === 2 && previewUnavailable;
            const done = step > s && !unavailable;
            const allowed = canOpen(s) && !unavailable;
            return (
              <li key={s} className="py-4">
                <div className="flex items-center justify-between gap-3">
                  <button
                    type="button"
                    disabled={!allowed}
                    onClick={() => allowed && setStep(s)}
                    className="flex min-w-0 flex-1 items-center gap-3 text-left disabled:opacity-40"
                    aria-expanded={open}
                    aria-label={`Шаг ${s}`}
                  >
                    <span
                      className={cx(
                        "grid size-8 flex-none place-items-center rounded-pill border-2 border-ink font-display text-caption",
                        open
                          ? "bg-accent text-ink"
                          : done
                            ? "bg-yellow text-ink"
                            : "bg-card text-muted",
                      )}
                    >
                      {done ? "✓" : s}
                    </span>
                    <span
                      className={cx(
                        "min-w-0 font-display text-section leading-heading",
                        unavailable ? "whitespace-nowrap" : "truncate",
                      )}
                    >
                      {titles[s]}
                    </span>
                  </button>
                  {done && s === 1 && photo && (
                    <img
                      src={photoFrameUrl(photo.id)}
                      alt="Ваш кадр"
                      className="h-11 w-8 flex-none rounded border-2 border-ink object-cover"
                    />
                  )}
                  {done && s === 2 && hasPreviewStep && preview?.result && (
                    <span className="hidden truncate text-xs font-bold text-muted sm:inline">
                      {preview.result.face_shape_name}, {preview.result.color_type_name}
                    </span>
                  )}
                  {unavailable && (
                    <span className="flex-none text-xs font-bold text-muted">
                      {preview?.status === "limited" ? "Лимит исчерпан" : "Недоступен"}
                    </span>
                  )}
                  {done && (
                    <button
                      type="button"
                      onClick={() => setStep(s)}
                      className="flex-none text-sm font-bold text-ink underline underline-offset-2"
                    >
                      {s === 2 && hasPreviewStep ? "Показать" : "Изменить"}
                    </button>
                  )}
                </div>

                {open && (
                  <div className="pt-4">
                    {s === 1 && (
                      <>
                        {razbor && !free && (
                          <p className="mb-3 rounded-card border-2 border-ink/20 bg-card px-3.5 py-2.5 text-sm font-medium">
                            После проверки фото сразу покажем <b className="font-bold">бесплатный мини-разбор</b>: форму лица, цветотип, палитру и 1 образ для примера.
                          </p>
                        )}
                        <ProductInputs
                          fields={
                            razbor
                              ? (product.fields ?? []).filter((field) => field.type === "photo")
                              : (product.fields ?? [])
                          }
                          inputs={inputs}
                          setInputs={setInputs}
                          photoInputs={photoInputs}
                          setPhotoInputs={(values) => {
                            setPhotoInputs(values);
                            // Для разбора после проверки фото сразу открываем шаг 2 (мини-разбор).
                            if (
                              razbor &&
                              !free &&
                              Object.values(values).some((ids) => ids.length > 0)
                            )
                              setStep(2);
                          }}
                          onBusy={setBusy}
                          disabled={busy}
                        />
                        <p className="mt-4 text-sm text-muted">
                          {razbor ? "Исходное фото удалим после обработки." : "Заполните поля. Исходные фото удалим после обработки."}
                        </p>
                      </>
                    )}

                    {s === 2 && hasPreviewStep && (
                      <FreePreviewCard
                        preview={preview}
                        loading={previewLoading}
                        price={price}
                        basePrice={basePrice}
                        promoCode={promoCode}
                        sourcePhotoUrl={photo ? photoFrameUrl(photo.id) : null}
                        onUnlock={openPayFromPreview}
                      />
                    )}

                    {s === payStep && (
                      <>
                        {razbor && previewNotice && (
                          <div
                            role="status"
                            className="mb-4 rounded-card border-heavy border-ink bg-peach/70 px-4 py-3 text-sm font-medium"
                          >
                            {previewNotice}
                          </div>
                        )}
                        {razbor ? (
                          <div className="space-y-5">
                            <div className="rounded-card border-2 border-ink bg-card p-4 shadow-pop-sm">
                              <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
                                Ваш заказ
                              </p>
                              <div className="mt-1.5 flex items-baseline justify-between gap-3">
                                <p className="font-display text-lead leading-snug">
                                  Персональный разбор внешности: 8 образов + PDF A4
                                </p>
                                <span className="shrink-0 whitespace-nowrap font-display text-lead">
                                  {promoCode && basePrice !== price ? (
                                    <>
                                      <s className="mr-1.5 text-sm font-normal text-muted">
                                        {basePrice} ₽
                                      </s>
                                      {price} ₽
                                    </>
                                  ) : (
                                    <>{price} ₽</>
                                  )}
                                </span>
                              </div>
                              {promoCode && basePrice !== price && (
                                <p className="mt-1 text-xs font-bold text-ink">
                                  Промокод {promoCode} применён (скидка {basePrice - price} ₽)
                                </p>
                              )}
                              <p className="mt-2 text-xs font-medium text-muted">
                                Чек и PDF придут на почту за 3–5 минут · Разовая оплата, без подписок
                              </p>
                            </div>

                            <div>
                              <label
                                className="block text-body font-bold"
                                htmlFor="guest-email"
                              >
                                Почта для PDF-разбора
                              </label>
                              <input
                                id="guest-email"
                                type="email"
                                inputMode="email"
                                autoComplete="email"
                                placeholder="you@mail.ru"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                onBlur={() => setEmailTouched(true)}
                                className={consumerInput}
                              />
                              {emailHint(email, emailTouched) && (
                                <ErrorText className="mt-2">{emailHint(email, emailTouched)}</ErrorText>
                              )}
                              {email.trim() !== "" && !emailHint(email, true) ? (
                                <p className="mt-2 text-sm text-muted">
                                  Проверьте почту: чек и разбор придут на{" "}
                                  <b className="text-ink">{email.trim()}</b>
                                </p>
                              ) : (
                                <p className="mt-1.5 text-caption text-muted">
                                  Пришлём чек и готовый PDF на A4 на эту почту.
                                </p>
                              )}
                            </div>

                            {me !== undefined && (
                              <div>
                                {!promoOpen ? (
                                  <button
                                    type="button"
                                    onClick={() => setPromoExpanded(true)}
                                    className="text-sm font-bold text-ink underline decoration-ink/40 underline-offset-4 hover:decoration-ink"
                                  >
                                    Есть промокод?
                                  </button>
                                ) : (
                                  <div>
                                    <label className="block text-body font-bold" htmlFor="promo-code">
                                      Промокод
                                    </label>
                                    <input
                                      id="promo-code"
                                      className={cx(consumerInput, "uppercase")}
                                      value={promoInput}
                                      onChange={(e) => changePromo(e.target.value)}
                                      placeholder="Введите промокод"
                                      disabled={busy || promoBusy || Boolean(promoCode)}
                                      readOnly={Boolean(promoCode)}
                                    />
                                    {promoCode ? (
                                      <p className="mt-2.5 inline-flex items-center gap-2 text-sm font-bold">
                                        <span
                                          aria-hidden
                                          className="grid size-6 place-items-center rounded-pill border-2 border-ink bg-yellow text-xs font-extrabold"
                                        >
                                          ✓
                                        </span>
                                        <span>Промокод применён</span>
                                      </p>
                                    ) : (
                                      <div className="mt-2.5">
                                        <button
                                          type="button"
                                          onClick={applyPromo}
                                          disabled={busy || promoBusy || !promoInput.trim()}
                                          className={cx(compactOutlineButton, "bg-card shadow-pop-sm")}
                                        >
                                          {promoBusy ? "Проверяем…" : "Применить"}
                                        </button>
                                      </div>
                                    )}
                                    {promoError && <ErrorText className="mt-2">{promoError}</ErrorText>}
                                  </div>
                                )}
                              </div>
                            )}

                            <div className="rounded-card border-2 border-ink/20 bg-card/70 px-4 py-3">
                              <p className="text-xs font-extrabold uppercase tracking-wider text-muted">
                                Перед оплатой
                              </p>
                              <label className="mt-1.5 flex min-h-11 items-center gap-3 text-sm leading-snug">
                                <input
                                  type="checkbox"
                                  name="privacy"
                                  checked={privacy}
                                  onChange={(e) => setPrivacy(e.target.checked)}
                                  className="size-6 shrink-0 accent-accent"
                                />
                                <span>
                                  Принимаю{" "}
                                  <a href="/privacy" target="_blank" className={strongLink}>
                                    политику конфиденциальности
                                  </a>
                                </span>
                              </label>
                              <label className="mt-1 flex min-h-11 items-center gap-3 text-sm leading-snug">
                                <input
                                  type="checkbox"
                                  name="pd_consent"
                                  checked={pdConsent}
                                  onChange={(e) => setPdConsent(e.target.checked)}
                                  className="size-6 shrink-0 accent-accent"
                                />
                                <span>
                                  Даю{" "}
                                  <a href="/consent" target="_blank" className={strongLink}>
                                    согласие на обработку персональных данных
                                  </a>
                                </span>
                              </label>
                              <p className="mt-2 text-xs leading-relaxed text-muted">
                                Оплата откроется на отдельной странице. После оплаты полный разбор
                                начнёт собираться сразу. Нажимая «Оплатить», вы принимаете условия{" "}
                                <a
                                  href="/offer"
                                  target="_blank"
                                  className="font-semibold text-ink underline underline-offset-2"
                                >
                                  публичной оферты
                                </a>
                                .
                              </p>
                            </div>
                          </div>
                        ) : me === null ? (
                          <LoginForm onDone={onLoggedIn} />
                        ) : (
                          <>
                            {me && (
                              <p className="mt-2 text-sm text-muted">
                                Вы вошли как{" "}
                                <b className="text-ink">{me.email}</b>
                              </p>
                            )}
                            <p className="mt-2 text-sm text-muted">
                              {w(
                                "Оплата откроется на отдельной странице. Готовое видео появится в вашем профиле: его можно скачать или поделиться ссылкой в течение 30 дней.",
                              )}
                            </p>
                          </>
                        )}
                      </>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ol>
        {error && <ErrorText className="mt-3">{error}</ErrorText>}
        <div className="mt-6">
          {step === 1 && (
            <button
              type="button"
              onClick={free ? pay : () => setStep(2)}
              disabled={busy || fieldsMissing}
              aria-busy={busy}
              className={cx(
                "flex w-full items-center justify-between",
                primaryButton,
              )}
            >
              <span>
                {busy
                  ? free
                    ? "Запускаем разбор…"
                    : "Проверяем фото…"
                  : free
                    ? "Сделать разбор"
                    : hasPreviewStep
                      ? "Получить бесплатный мини-разбор"
                      : "Продолжить"}
              </span>
              <ArrowIcon />
            </button>
          )}
          {step === 1 && fieldsMissing && !busy && (
            <p className="mt-2 text-center text-xs text-muted">
              Сначала загрузите фото, чтобы продолжить.
            </p>
          )}
          {step === payStep && (razbor || me !== null) && (
            <button
              type="button"
              onClick={pay}
              disabled={
                busy || (!razbor && me === undefined) || fieldsMissing
              }
              aria-busy={busy}
              className={cx(
                "flex w-full items-center justify-between",
                primaryButton,
              )}
            >
              <span>{busy ? "Открываем оплату…" : "Оплатить"}</span>
              <span className="shrink-0 whitespace-nowrap">
                {price} ₽
              </span>
            </button>
          )}
        </div>
        </main>
      </div>
    </div>
  );
}

/** Стрелка на кнопке: иконкой, а не текстовым символом. */
function ArrowIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className="size-6 fill-none stroke-current" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  );
}
