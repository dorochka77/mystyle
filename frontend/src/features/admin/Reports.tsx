"use client";
import { paymentStatusLabel, orderStatusLabel, generationStatusLabel, receiptStatusLabel, receiptEmailStatusLabel, refundStatusLabel } from "@/features/order/status";
import type { Layout } from "@/features/admin/AdminShell";
import { ErrorText } from "@/shared/ui/ErrorText";
import { ConfirmPanel } from "@/features/admin/ConfirmPanel";
import { dangerOutlineButton } from "@/shared/ui/styles";

import { useEffect, useState, type ReactNode } from "react";
import { useAdminResource } from "@/features/admin/useAdminResource";
import { Select } from "@/shared/ui/Select";
import type { AdminPayment, UserOrder } from "@/features/admin/admin";
import { deletePayment, deleteUser, getPayment, setUserFreeAccess, userOrders } from "@/features/admin/admin";
import { money, moscowDateTime } from "@/shared/lib/format";
import { DataTable, Pagination } from "@/features/admin/DataTable";
import { GenerationDetail } from "@/features/admin/GenerationDetail";
import { btnGhost, pagePad, toolbarInput, toolbarSelect } from "@/features/admin/styles";
import { RefundAction } from "@/features/admin/RefundAction";

function Notice({ error }: { error: string | null }) {
  return error ? (
    <ErrorText>{error}</ErrorText>
  ) : (
    <p className="text-muted" role="status">
      Загружаем…
    </p>
  );
}

const PERIODS = [
  { value: "today", label: "Сегодня" },
  { value: "week", label: "Неделя" },
  { value: "month", label: "Месяц" },
  { value: "all", label: "Всё время" },
] as const;

export function Summary({ layout = inlineLayout }: { layout?: ReportLayout }) {
  const [period, setPeriod] = useState("all");
  const { data, error } = useAdminResource("/api/admin/summary", { period });
  const select = (
    <Select aria-label="Период" className={toolbarSelect} value={period} options={PERIODS} onChange={setPeriod} />
  );
  if (!data) return layout(<div className={pagePad}><Notice error={error} /></div>, { toolbar: select });
  const cards = [
    ["Новые пользователи", data.users],
    ["Успешные платежи", data.payments_succeeded],
    ["Получено оплат", money(data.revenue_kopecks)],
    ["Возвраты", money(data.refunds_kopecks)],
    ["Готовые ролики", data.fulfilled],
    ["В обработке", data.processing],
    ["Ошибки генерации", data.failed],
    ["Требуют проверки", data.needs_review],
    ["Расходы на покупки", money(data.customer_generation_cost_kopecks)],
    ["Расходы на примеры", money(data.example_generation_cost_kopecks)],
  ];
  return layout(
    <section aria-label="Сводка" className={pagePad}>
      <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(([label, value]) => (
          <div key={label} className="rounded-card border border-line bg-card p-4">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="mt-2 text-2xl font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
    </section>,
    { toolbar: select },
  );
}

const PAGE_SIZE = 50;

function useFilter() {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const apply = () => {
    setQuery(search.trim());
    setOffset(0);
  };
  return { search, setSearch, query, offset, setOffset, apply };
}

/** Both reports submit the same search/page-reset contract; payment state is an extra filter. */
function ReportFilters({ filter, label, children }: {
  filter: ReturnType<typeof useFilter>; label: string; children?: ReactNode;
}) {
  return <form role="search" className="flex w-full flex-wrap items-center gap-2 lg:w-auto" onSubmit={(event) => { event.preventDefault(); filter.apply(); }}>
    <input aria-label={label} placeholder={label} className={toolbarInput} type="search" value={filter.search} onChange={(event) => filter.setSearch(event.target.value)} maxLength={254} />
    {children}
    <button className={btnGhost}>Найти</button>
  </form>;
}

type ReportLayout = Layout;
const inlineLayout: ReportLayout = (content, options) => <>{options?.toolbar}{content}</>;

type PickedUser = { id: string; email: string; created_at: string; orders: number; free_access?: boolean };

const ORDER_PAGE = 20;

function UserDetail({
  user,
  openedOrder,
  onOpenOrder,
  onDeleted,
}: {
  user: PickedUser;
  openedOrder: string | null;
  onOpenOrder: (orderId: string) => void;
  onDeleted: () => void;
}) {
  const [rows, setRows] = useState<UserOrder[] | null>(null);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [free, setFree] = useState(user.free_access === true);
  const [freeBusy, setFreeBusy] = useState(false);
  const [freeError, setFreeError] = useState<string | null>(null);
  useEffect(() => {
    let current = true;
    void userOrders(user.id, ORDER_PAGE, offset).then((result) => {
      if (!current) return;
      if (result.ok) {
        setRows(result.data.items);
        setTotal(result.data.total);
      } else setError(result.message);
    });
    return () => {
      current = false;
    };
  }, [user.id, offset]);
  if (openedOrder) return <GenerationDetail orderId={openedOrder} />;
  return (
    <section aria-label={`Пользователь ${user.email}`}>
      <div className={pagePad}>
        <h2 className="text-section font-semibold break-all">{user.email}</h2>
        <dl className="mt-4 grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2">
          <div><dt className="text-muted">Регистрация</dt><dd>{moscowDateTime(user.created_at)}</dd></div>
          <div><dt className="text-muted">Оплаченных покупок</dt><dd>{user.orders}</dd></div>
        </dl>
      </div>
      <h3 className={`${pagePad} pb-0 font-semibold`}>Заказы</h3>
      {!rows ? (
        <div className={pagePad}><Notice error={error} /></div>
      ) : (
        <>
          <DataTable
            rows={rows}
            rowKey={(order) => order.id}
            empty="Заказов нет."
            onOpen={(order) => onOpenOrder(order.id)}
            openLabel={(order) => `Открыть заказ ${order.template}`}
            columns={[
              { key: "created", label: "Дата", cell: (order) => moscowDateTime(order.created_at) },
              { key: "template", label: "Товар", cell: (order) => order.template },
              { key: "status", label: "Статус", cell: (order) => orderStatusLabel(order.status) },
              { key: "amount", label: "Сумма", cell: (order) => money(order.amount_kopecks) },
            ]}
          />
          <Pagination offset={offset} limit={ORDER_PAGE} total={total} onChange={setOffset} />
        </>
      )}
      <div className={`${pagePad} mt-6`}>
        <h3 className="font-semibold">Бесплатный доступ</h3>
        <p className="mt-1 text-sm text-muted">
          {free
            ? "Сейчас разбор и «Образ в других цветах» для этой почты бесплатные."
            : "Можно выдать этой почте бесплатный разбор и «Образ в других цветах»."}
        </p>
        <button
          type="button"
          className={`${btnGhost} mt-3`}
          disabled={freeBusy}
          onClick={() => {
            void (async () => {
              setFreeBusy(true);
              setFreeError(null);
              const result = await setUserFreeAccess(user.id, !free);
              setFreeBusy(false);
              if (!result.ok) {
                setFreeError(result.message);
                return;
              }
              setFree(result.data.free_access);
            })();
          }}
        >
          {free ? "Забрать бесплатный доступ" : "Выдать бесплатный доступ"}
        </button>
        {freeError && <ErrorText className="mt-2">{freeError}</ErrorText>}
      </div>
      <div className={`${pagePad} mt-6`}>
        <h3 className="font-semibold">Настройки</h3>
        <p className="mt-1 text-sm text-muted">Удаление необратимо и стирает все данные этого человека из нашей базы.</p>
        {confirm ? (
          <ConfirmPanel
            title={`Удалить пользователя ${user.email}?`}
            confirmLabel="Удалить насовсем"
            busy={busy}
            onConfirm={() => {
              void (async () => {
                setBusy(true);
                setMessage(null);
                const result = await deleteUser(user.id);
                setBusy(false);
                if (!result.ok) {
                  setConfirm(false);
                  setMessage(result.message);
                  return;
                }
                onDeleted();
              })();
            }}
            onClose={() => setConfirm(false)}
          >
            Аккаунт, сессии, исходные фото, заказы, ролики и записи об оплате будут удалены из базы
            насовсем. У Robokassa и в резервных копиях данные могут остаться до их ротации.
          </ConfirmPanel>
        ) : (
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button type="button" className={dangerOutlineButton} disabled={busy} onClick={() => setConfirm(true)}>
              Удалить пользователя
            </button>
            {message && <ErrorText>{message}</ErrorText>}
          </div>
        )}
        {confirm && message && <ErrorText className="mt-3">{message}</ErrorText>}
      </div>
    </section>
  );
}

export function Users({ layout = inlineLayout }: { layout?: ReportLayout }) {
  const filter = useFilter();
  const [selected, setSelected] = useState<PickedUser | null>(null);
  const [openedOrder, setOpenedOrder] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const { data, error } = useAdminResource("/api/admin/users", {
    search: filter.query,
    limit: String(PAGE_SIZE),
    offset: String(filter.offset),
  }, reload);
  if (selected)
    return layout(
      <UserDetail
        key={selected.id}
        user={selected}
        openedOrder={openedOrder}
        onOpenOrder={setOpenedOrder}
        onDeleted={() => {
          setSelected(null);
          setOpenedOrder(null);
          setReload((n) => n + 1);
        }}
      />,
      {
        back: () => (openedOrder ? setOpenedOrder(null) : setSelected(null)),
        title: openedOrder ? "Генерация" : "Пользователь",
      },
    );
  return layout(
    <section aria-label="Пользователи">
      {!data ? (
        <div className={pagePad}><Notice error={error} /></div>
      ) : (
        <>
          <DataTable
            rows={data.items}
            rowKey={(u) => u.id}
            empty="Пользователей не найдено."
            onOpen={(u) => {
              setOpenedOrder(null);
              setSelected(u);
            }}
            openLabel={(u) => `Открыть ${u.email}`}
            columns={[
              { key: "email", label: "Почта", cell: (u) => (
                <span className="break-all">
                  {u.email}
                  {u.free_access ? <span className="ml-2 text-muted">бесплатно</span> : null}
                </span>
              ) },
              {
                key: "created",
                label: "Регистрация",
                cell: (u) => moscowDateTime(u.created_at),
              },
              {
                key: "orders",
                label: "Покупки",
                cell: (u) => u.orders,
              },
            ]}
          />
          <Pagination {...data} onChange={filter.setOffset} />
        </>
      )}
    </section>,
    { toolbar: <ReportFilters filter={filter} label="Поиск по почте" />, meta: data ? String(data.total) : undefined },
  );
}

function PaymentDetail({ p, onUpdated, onDeleted }: {
  p: AdminPayment; onUpdated: (next: AdminPayment) => void; onDeleted: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  async function refresh() {
    const result = await getPayment(p.id);
    if (result.ok) onUpdated(result.data);
    else setMessage(result.message);
  }
  const rows: [string, ReactNode][] = [
    ["Дата", moscowDateTime(p.created_at)],
    ["Покупатель", p.email ?? "Почта не указана"],
    ["Видео", p.template],
    ["Сумма", money(p.amount_kopecks)],
    ["Оплата", paymentStatusLabel(p.payment_status)],
    ["Платёж в Robokassa", p.provider_payment_id ?? "Ещё не получен"],
    ["Заказ", orderStatusLabel(p.order_status)],
    ["Генерация", p.generation_status ? generationStatusLabel(p.generation_status) : "—"],
    [
      "Чек",
      p.receipt_status ? (
        <>
          {receiptStatusLabel(p.receipt_status)}
          {p.receipt_url && (
            <>
              {" · "}
              <a className="underline" href={p.receipt_url} target="_blank" rel="noreferrer">
                Открыть чек
              </a>
            </>
          )}
        </>
      ) : (
        "—"
      ),
    ],
    ["Письмо с чеком", p.email_status ? receiptEmailStatusLabel(p.email_status) : "—"],
  ];
  return (
    <section aria-label="Платёж" className={pagePad}>
      <h2 className="text-section font-semibold">{money(p.amount_kopecks)}</h2>
      <p className="mt-1 text-sm text-muted break-all">{p.email ?? "Почта не указана"}</p>
      <dl className="mt-6 grid divide-y divide-line border-y border-line text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="grid gap-1 py-3 sm:grid-cols-4 sm:gap-4">
            <dt className="text-muted">{k}</dt>
            <dd className="break-all sm:col-span-3">{v}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-6">
        <h3 className="font-semibold">Действия с платежом</h3>
        <p className="mt-1 max-w-prose text-sm text-muted">
          Возврат отправляет деньги через Robokassa. Удаление стирает запись, заказ и файлы только в нашей
          базе и не отменяет платёж в Robokassa.
        </p>
        {confirm ? (
          <ConfirmPanel
            title="Удалить платёж из базы?"
            confirmLabel="Удалить насовсем"
            busy={busy}
            onConfirm={() => {
              void (async () => {
                setBusy(true);
                setMessage(null);
                const result = await deletePayment(p.id);
                setBusy(false);
                if (!result.ok) {
                  setConfirm(false);
                  setMessage(result.message);
                  return;
                }
                onDeleted();
              })();
            }}
            onClose={() => setConfirm(false)}
          >
            Запись об оплате, связанный заказ и готовые файлы будут удалены из нашей базы. Аккаунт
            покупателя останется. В Robokassa платёж сам по себе не отменяется.
          </ConfirmPanel>
        ) : (
          <div className="mt-4 flex flex-wrap items-start gap-3">
            <div className="min-w-0">
              <RefundAction payment={p} onDone={() => void refresh()} />
            </div>
            <button
              type="button"
              className={`ml-auto ${dangerOutlineButton}`}
              disabled={busy}
              onClick={() => setConfirm(true)}
            >
              Удалить платёж
            </button>
          </div>
        )}
        {message && <ErrorText className="mt-3">{message}</ErrorText>}
      </div>
    </section>
  );
}

export function Payments({ layout = inlineLayout }: { layout?: ReportLayout }) {
  const filter = useFilter();
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState<AdminPayment | null>(null);
  const [reload, setReload] = useState(0);
  const { data, error } = useAdminResource("/api/admin/payments", {
    search: filter.query,
    status,
    limit: String(PAGE_SIZE),
    offset: String(filter.offset),
  }, reload);
  if (selected)
    return layout(
      <PaymentDetail
        key={selected.id}
        p={selected}
        onUpdated={(next) => {
          setSelected(next);
          setReload((n) => n + 1);
        }}
        onDeleted={() => {
          setSelected(null);
          setReload((n) => n + 1);
        }}
      />,
      { back: () => setSelected(null), title: "Платёж" },
    );
  return layout(
    <section aria-label="Платежи">
      {!data ? (
        <div className={pagePad}><Notice error={error} /></div>
      ) : (
        <>
          <DataTable
            rows={data.items}
            rowKey={(p) => p.id}
            empty="Платежей не найдено."
            onOpen={(p) => setSelected(p)}
            openLabel={(p) => `Открыть платёж ${p.email ?? p.template}`}
            columns={[
              { key: "created", label: "Дата и время", cell: (p) => moscowDateTime(p.created_at) },
              {
                key: "email",
                label: "Почта",
                cell: (p) => <span className="break-all">{p.email ?? "Почта не указана"}</span>,
              },
              { key: "template", label: "Товар", cell: (p) => p.template },
              { key: "amount", label: "Сумма", cell: (p) => money(p.amount_kopecks) },
              {
                key: "payment",
                label: "Статус",
                cell: (p) => (p.refund_status ? refundStatusLabel(p.refund_status) : paymentStatusLabel(p.payment_status)),
              },
            ]}
          />
          <Pagination {...data} onChange={filter.setOffset} />
        </>
      )}
    </section>,
    { toolbar: <ReportFilters filter={filter} label="Почта, номер заказа или платежа">
      <Select
        aria-label="Статус оплаты"
        className={toolbarSelect}
        value={status}
        options={[
          { value: "", label: "Все статусы" },
          ...["created", "pending", "succeeded", "canceled", "unknown"].map((s) => ({ value: s, label: paymentStatusLabel(s) })),
        ]}
        onChange={(next) => {
          setStatus(next);
          filter.setOffset(0);
        }}
      />
    </ReportFilters>,
    meta: data ? String(data.total) : undefined },
  );
}
