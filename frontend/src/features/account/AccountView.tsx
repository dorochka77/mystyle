"use client";
import { cx, smallButton, smallOutlineButton } from "@/shared/ui/styles";
import { orderStatusLabel } from "@/features/order/status";
import { StatusBadge } from "@/shared/ui/StatusBadge";
import { ErrorText } from "@/shared/ui/ErrorText";
import { moscowDateTime } from "@/shared/lib/format";

import { useCallback, useEffect, useState } from "react";
import { LoginForm } from "@/features/auth/LoginForm";
import { getMe, logout, type Me } from "@/features/auth/auth";
import { listOrders, nav, type OrderListItem } from "@/features/order/orders";
import { Logo } from "@/shared/ui/Logo";
import { SiteMenu } from "@/features/site/SiteMenu";

const PAGE_SIZE = 20;

const GROUPS: { title: string; statuses: string[] }[] = [
  { title: "Ждут оплаты", statuses: ["awaiting_payment"] },
  { title: "Создаются", statuses: ["paid", "generating", "needs_review"] },
  { title: "Готовы", statuses: ["fulfilled"] },
  { title: "Не получились", statuses: ["failed", "refunding", "refunded", "canceled"] },
];

/** «Мои видео»: заказы покупателя по состояниям. Без входа — форма входа. */
export function AccountView() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [orders, setOrders] = useState<OrderListItem[] | null>(null);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [leaving, setLeaving] = useState(false);

  const load = useCallback(async () => {
    const m = await getMe();
    if (!m.ok) {
      setMe(null);
      return;
    }
    setMe(m.data);
    const o = await listOrders(PAGE_SIZE, offset);
    if (o.ok) {
      setOrders(o.data.items);
      setTotal(o.data.total);
    } else setError(o.message);
  }, [offset]);

  useEffect(() => {
    void load();
  }, [load]);

  async function leave() {
    setLeaving(true);
    const result = await logout();
    if (result.ok) nav.go("/");
    else { setError(result.message); setLeaving(false); }
  }

  return (
    <main className="mx-auto min-h-dvh max-w-purchase px-page-gutter pt-page-gutter pb-16 lg:max-w-purchase-wide">
      <header className="flex items-center justify-between">
        <a href="/" className="text-control"><Logo /></a>
        <SiteMenu />
      </header>
      <h1 className="mt-10 font-display text-title leading-heading">Мои видео</h1>

      {me === undefined && <p className="mt-6 text-muted">Загружаем…</p>}

      {me === null && (
        <>
          <p className="mt-4 text-muted">
            Войдите по почте, чтобы увидеть свои заказы.
          </p>
          <LoginForm onDone={() => void load()} />
        </>
      )}

      {me && (
        <>
          <section
            aria-label="Аккаунт"
            className="mt-6 flex items-center gap-3 rounded-card border border-line p-4"
          >
            <span
              aria-hidden
              className="flex size-10 shrink-0 items-center justify-center rounded-full bg-ink font-semibold uppercase text-paper"
            >
              {me.email.slice(0, 1)}
            </span>
            <p className="min-w-0 flex-1 text-sm leading-tight">
              <span className="block text-muted">Вы вошли как</span>
              <b className="block truncate" title={me.email}>{me.email}</b>
            </p>
            <button
              type="button"
              onClick={() => void leave()}
              disabled={leaving}
              className={cx("shrink-0", smallOutlineButton)}
            >
              Выйти
            </button>
          </section>

          {error && <ErrorText className="mt-6">{error}</ErrorText>}
          {orders && total === 0 && (
            <p className="mt-6 text-muted">
              Видео пока нет.{" "}
              <a href="/#products" className="font-semibold text-ink underline">
                Выбрать видео в каталоге
              </a>
            </p>
          )}
          {orders && total > 0 && (
            <>
              {GROUPS.map((g) => {
                const items = orders.filter((o) => g.statuses.includes(o.status));
                if (!items.length) return null;
                return (
                  <section key={g.title} aria-label={g.title}>
                    <h2 className="mt-8 eyebrow">{g.title} · {items.length}</h2>
                    <ul className="mt-3 divide-y divide-line border-y border-line">
                      {items.map((o) => (
                        <li key={o.id}>
                          <a href={`/orders/${o.id}`} className="flex items-center justify-between gap-3 py-3">
                            <span className="min-w-0">
                              <b className="block truncate">{o.product_title}</b>
                              <span className="text-sm text-muted">
                                {moscowDateTime(o.created_at)} · {o.amount_rub} ₽
                              </span>
                            </span>
                            {o.status === "awaiting_payment" ? (
                              <span className={cx("shrink-0", smallButton)}>
                                Продолжить оплату
                              </span>
                            ) : (
                              <StatusBadge tone={o.status === "fulfilled" ? "solid" : "outline"}>
                                {orderStatusLabel(o.status)}
                              </StatusBadge>
                            )}
                          </a>
                        </li>
                      ))}
                    </ul>
                  </section>
                );
              })}
              {total > PAGE_SIZE && (
                <div className="mt-6 flex flex-wrap items-center justify-between gap-3 text-sm">
                  <p className="text-muted">
                    {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} из {total}
                  </p>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      className={smallOutlineButton}
                      disabled={offset === 0}
                      onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                    >
                      Назад
                    </button>
                    <button
                      type="button"
                      className={smallOutlineButton}
                      disabled={offset + PAGE_SIZE >= total}
                      onClick={() => setOffset(offset + PAGE_SIZE)}
                    >
                      Далее
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </>
      )}
    </main>
  );
}
