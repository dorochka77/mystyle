"use client";
import { useEffect } from "react";
import { nav, orderVideoUrl } from "@/features/order/orders";
import { useOrder, type View } from "@/features/order/useOrder";
import { RazborProgress } from "@/features/order/RazborProgress";
import { RazborResult } from "@/features/order/RazborResult";
import { useRazbor } from "@/features/order/useRazbor";
import { VideoActions } from "@/features/order/VideoActions";
import { VideoExpiry } from "@/features/order/VideoExpiry";
import { cx, outlineButton, primaryButton } from "@/shared/ui/styles";
import { ErrorText } from "@/shared/ui/ErrorText";
import { OPERATOR } from "@/features/legal/legal";
import { SiteHeader } from "@/features/site/SiteMenu";
import { ResultMedia, wordsFor } from "@/shared/ui/ResultMedia";

const TITLES: Record<View, string> = {
  making: "Делаем разбор",
  ready: "Разбор готов",
  expired: "Срок хранения истёк",
  failed: "Не удалось сделать разбор",
  needs_review: "Проверяем заказ",
  refunding: "Возвращаем деньги",
  refunded: "Деньги вернули",
  canceled: "Оплата отменена",
  waiting: "Ждём подтверждение оплаты",
  unknown: "Проверяем оплату",
};

const TEXTS: Record<View, string> = {
  making: "Заказ принят, разбор делается. Страницу можно не закрывать: всё появится здесь.",
  ready: "Разбор ваш: смотрите и сохраняйте в PDF.",
  expired: "Разбор хранится 30 дней, этот срок прошёл.",
  failed: `Создание завершилось ошибкой. Напишите нам на ${OPERATOR.email} — разберёмся.`,
  needs_review:
    "Не удалось автоматически подтвердить состояние заказа. Повторно деньги не спишем — проверим вручную.",
  refunding: "Разбор не получился. Возвращаем деньги на карту, ничего делать не нужно.",
  refunded: "Разбор не получился, деньги вернули. Обычно они приходят на карту за несколько дней.",
  canceled: "Деньги не списаны. Можно попробовать оплатить ещё раз.",
  waiting:
    "Обычно это занимает до минуты, иногда банк подтверждает дольше. Страница обновится сама. Если вы не завершили оплату, вернитесь к ней.",
  unknown: "Связываемся с платёжной системой. Деньги не спишутся дважды.",
};

const SPINNER: View[] = ["making", "waiting", "unknown", "refunding"];

/**
 * Страница заказа после оплаты. Статус берём только с сервера. Покупателю не показываем
 * исходные фото, номер заказа и номер операции в платёжке — только видео и понятный статус.
 */
export function OrderStatus({ id }: { id: string }) {
  const { order, error, busy, view, done, stalled, recheck, retry } = useOrder(id);
  // Доплата «другие цвета» живёт внутри разбора: её страница сразу ведёт в разбор.
  const parent = order?.parent_order_id;
  useEffect(() => {
    if (parent) nav.go(`/orders/${encodeURIComponent(parent)}`);
  }, [parent]);
  const w = wordsFor(order?.kind);
  const paid = Boolean(order && order.status !== "awaiting_payment" && order.status !== "canceled");
  const {
    razbor,
    stalled: razborStalled,
    recheck: razborRecheck,
    refresh: razborRefresh,
  } = useRazbor(id, paid && !parent, order?.status);

  const waiting = Boolean(order && razbor && razbor.status !== "succeeded");
  return (
    <div className="mx-auto flex min-h-dvh max-w-purchase flex-col md:max-w-report">
      <SiteHeader
        className="px-page-gutter pt-page-gutter"
        account
        extra={order?.test_mode && <span className="rounded-pill bg-accent px-3 py-1 text-xs text-on-accent">Тест</span>}
      />

      <main
        className={cx(
          "flex-1 px-page-gutter pt-5 pb-16",
          waiting && "flex flex-col items-center justify-center pb-20 text-center",
        )}
        aria-live="polite"
      >
        {order && !waiting && (
          <h1 className="font-display text-display leading-heading">{order.product_title}</h1>
        )}
        {order && razbor && razbor.status === "succeeded" && razbor.expired ? (
          <p className="mt-4 text-body text-muted" role="status">
            Срок хранения разбора закончился: через 30 дней после готовности мы удаляем картинки,
            PDF и копию фото.
          </p>
        ) : order && razbor && razbor.status === "succeeded" ? (
          <RazborResult orderId={order.id} razbor={razbor} onChanged={razborRefresh} />
        ) : order && razbor ? (
          <RazborProgress
            orderId={order.id}
            razbor={razbor}
            stalled={razborStalled}
            recheck={razborRecheck}
          />
        ) : order && view === "ready" ? (
          <ResultMedia
            kind={order.kind}
            label={w("Ваше видео")}
            src={orderVideoUrl(order.id)}
            autoPlay
            className="mx-auto mt-5 aspect-portrait max-h-order-cover-height"
          />
        ) : view === "making" && !stalled ? (
          <div className="mt-8 flex justify-center" aria-hidden>
            <span className="size-12 animate-spin rounded-pill border-4 border-stone border-t-accent" />
          </div>
        ) : (
          view &&
          SPINNER.includes(view) &&
          !stalled && (
            <div className="mt-6 flex justify-center" aria-hidden>
              <span className="size-12 animate-spin rounded-pill border-4 border-line border-t-accent" />
            </div>
          )
        )}
        {view && order && !razbor && (
          <>
            <h2 className="mt-5 font-display text-section leading-heading">
              {w(TITLES[view])}
              {view === "ready" && " ✓"}
            </h2>
            {order.details?.map(([label, value]) => (
              <p key={label} className="mt-1 text-sm">
                {label}: <b>{value}</b>
              </p>
            ))}
            <p className="mt-2 text-sm text-muted">{w(TEXTS[view])}</p>
            {stalled && (
              <div className="mt-4">
                <p className="text-sm text-muted">
                  Подтверждение задерживается. Если деньги списались, видео начнёт создаваться
                  автоматически — можно закрыть страницу и проверить позже в «Моих видео».
                </p>
                <button type="button" onClick={recheck} className={cx("mt-3", outlineButton)}>
                  Проверить ещё раз
                </button>
              </div>
            )}
            {view === "ready" && (
              <>
                <VideoActions
                  orderId={order.id}
                  shareUrl={order.share_url}
                  title={order.product_title}
                />
                <VideoExpiry expiresAt={order.video_expires_at} />
              </>
            )}
            {!done && (
              <button
                type="button"
                onClick={retry}
                disabled={busy}
                aria-busy={busy}
                className={cx("mt-6 flex w-full items-center justify-between", primaryButton)}
              >
                <span>{view === "canceled" ? "Оплатить ещё раз" : "Вернуться к оплате"}</span>
                <span>{order.amount_rub} ₽</span>
              </button>
            )}
          </>
        )}
        {error && (
          <div className="mt-4 max-w-md space-y-4">
            <ErrorText>{error}</ErrorText>
            {!order && (
              <div className="rounded-card border-heavy border-ink bg-card p-5 text-left">
                <p className="text-sm text-muted">
                  Чтобы открыть заказ, нужно войти в аккаунт, с которого вы его оформляли.
                  Если вы открыли ссылку в другом браузере или вышли из аккаунта — войдите по почте.
                </p>
                <div className="mt-4 flex flex-wrap gap-3">
                  <a href="/login" className={cx("inline-block text-center", primaryButton)}>
                    Войти
                  </a>
                  <a href="/account" className={cx("inline-block text-center", outlineButton)}>
                    Мои разборы
                  </a>
                </div>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
