"use client";
import { ResultMedia, wordsFor } from "@/shared/ui/ResultMedia";

import type { Product } from "@/features/catalog/api";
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

const STEPS: Step[] = [1, 2];

const RAZBOR_SLUG = "razbor";

const RAZBOR_TITLES: Record<Step, string> = {
  1: "Ваше фото",
  2: "Оплата",
};

const TITLES: Record<Step, string> = {
  1: "Ваши данные",
  2: "Создание видео",
};

/**
 * Экран заказа (дизайн «Кино», 25.11.2026): заказ собирается списком из двух шагов: фото и оплата. Секунды и цену при создании не показываем: цена только на кнопке «Оплатить».
 * Открыт один шаг, готовые свёрнуты с кратким итогом и кнопкой «Изменить».
 */

export function ProductFlow({ product }: { product: Product }) {
  const {
    inputs,
    setInputs,
    fieldsMissing,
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
  const razbor = product.slug === RAZBOR_SLUG;
  const titles = razbor ? RAZBOR_TITLES : TITLES;
  // Пробный режим: без входа и оплаты, остаётся один шаг с фото.
  const free = product.free === true;
  const steps = free ? STEPS.slice(0, 1) : STEPS;

  return (
    <div className="flex min-h-dvh flex-col">
      <div className="mx-auto w-full max-w-checkout flex-1 px-5 pb-10">
        <SiteHeader className="py-4" account />
        <main>
        <p className="eyebrow">
          Ваш заказ
          {!free && (
            <>
              <span aria-hidden className="text-muted">{" · "}</span>
              <span className="text-muted" aria-live="polite">Шаг {step} из 2</span>
            </>
          )}
        </p>
        <div className="mt-1.5 flex flex-wrap items-baseline gap-2">
          <h1 className="font-display text-title leading-heading">{product.title}</h1>
          {!razbor && <KindPill kind={product.kind} />}
        </div>

        {/* Пример всегда на экране: проигрывается один раз со звуком, если браузер разрешил.
            Загруженное фото сюда не попадает — только маленькой миниатюрой в шаге. */}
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

        <ol className="mt-6 border-t border-line" aria-label="Шаги">
          {steps.map((s) => {
            const done = s < step;
            const open = s === step;
            return (
              <li key={s} className="border-b border-line py-4">
                {steps.length > 1 && (
                <button
                  type="button"
                  aria-label={`Шаг ${s}`}
                  aria-current={open ? "step" : undefined}
                  disabled={!canOpen(s) || busy || open}
                  onClick={() => setStep(s)}
                  className="flex w-full items-center gap-3.5 text-left"
                >
                  <span
                    aria-hidden
                    className={cx(
                      "grid size-7 flex-none place-items-center rounded-pill border-control text-caption font-semibold",
                      done
                        ? "border-accent bg-accent text-on-accent"
                        : open
                          ? "border-ink"
                          : "border-stone text-muted",
                    )}
                  >
                    {done ? "✓" : s}
                  </span>
                  <span
                    aria-hidden
                    className={cx(
                      "flex-1 font-semibold",
                      !open && !done && "text-muted",
                    )}
                  >
                    {w(titles[s])}
                  </span>
                  {!open && done && (
                    <span
                      aria-hidden
                      className="flex items-center gap-2.5 text-sm text-muted"
                    >
                      {s === 1 && photo && (
                        // eslint-disable-next-line @next/next/no-img-element -- приватная картинка с cookie
                        <img
                          src={photoFrameUrl(photo.id)}
                          alt="Ваш кадр"
                          className="h-11 w-8 rounded-thumb object-cover"
                        />
                      )}
                      <span className="text-ink underline underline-offset-2">
                        Изменить
                      </span>
                    </span>
                  )}
                </button>
                )}
                {open && (
                  <div className={steps.length > 1 ? "mt-4" : undefined}>
                    {s === 1 && (
                      <>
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
                            // Разбор: принятое фото сразу открывает оплату.
                            // Пожелание остаётся на шаге оплаты, чтобы его не пропустить.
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
                    {s === 2 && (
                      <>
                            {razbor && (
                              <ProductInputs
                                fields={(product.fields ?? []).filter((field) => field.type !== "photo")}
                                inputs={inputs}
                                setInputs={setInputs}
                                disabled={busy}
                              />
                            )}
                            {razbor && me !== undefined && (
                              <div className="mt-4">
                                <label className="text-sm font-semibold" htmlFor="promo-code">
                                  Промокод
                                </label>
                                <div className="mt-1 flex flex-wrap gap-2">
                                  <input
                                    id="promo-code"
                                    className="form-control min-w-0 flex-1 bg-card px-3 py-2 text-body uppercase"
                                    value={promoInput}
                                    maxLength={32}
                                    autoComplete="off"
                                    placeholder="Если есть"
                                    disabled={busy || promoBusy}
                                    onChange={(e) => changePromo(e.target.value)}
                                  />
                                  {promoCode ? (
                                    <button
                                      type="button"
                                      className={compactOutlineButton}
                                      onClick={clearPromo}
                                      disabled={busy}
                                    >
                                      Убрать
                                    </button>
                                  ) : (
                                    <button
                                      type="button"
                                      className={compactOutlineButton}
                                      onClick={() => void applyPromo()}
                                      disabled={busy || promoBusy || promoInput.trim() === ""}
                                    >
                                      {promoBusy ? "Проверяем…" : "Применить"}
                                    </button>
                                  )}
                                </div>
                                {promoError && <ErrorText className="mt-2">{promoError}</ErrorText>}
                                {promoCode && (
                                  <p className="mt-2 text-sm text-muted">
                                    Промокод {promoCode} применён: {price} ₽ вместо {basePrice} ₽.
                                  </p>
                                )}
                              </div>
                            )}
                        {razbor ? (
                          <div className="mt-5">
                            <label
                              className="block font-display text-section leading-heading"
                              htmlFor="guest-email"
                            >
                              Почта для чека и разбора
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
                            {email.trim() !== "" && !emailHint(email, true) && (
                              <p className="mt-2 text-sm text-muted">
                                Проверьте почту: чек и разбор придут на{" "}
                                <b className="text-ink">{email.trim()}</b>
                              </p>
                            )}
                            <label className="mt-3 flex min-h-11 items-center gap-3 text-sm leading-snug">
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
                            <p className="mt-2 text-sm text-muted">
                              Оплата откроется на отдельной странице. После оплаты разбор начнёт
                              собираться сразу, обычно это несколько минут.
                            </p>
                            <p className="mt-2 text-sm text-muted">
                              Нажимая «Оплатить», вы принимаете условия{" "}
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
                : "Продолжить"}
          </span>
          <ArrowIcon />
        </button>
      )}
      {step === 2 && (razbor || me !== null) && (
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
          <span>
            {promoCode && basePrice !== price ? (
              <>
                <s className="mr-2 font-normal opacity-70">{basePrice} ₽</s>
                {price} ₽
              </>
            ) : (
              <>{price} ₽</>
            )}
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
