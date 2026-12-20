"use client";

import { useState } from "react";
import type { Layout } from "@/features/admin/AdminShell";
import { useAdminResource } from "@/features/admin/useAdminResource";
import { pagePad, toolbarSelect } from "@/features/admin/styles";
import { Select } from "@/shared/ui/Select";
import { ErrorText } from "@/shared/ui/ErrorText";
import { money } from "@/shared/lib/format";

const PERIODS = [
  { value: "today", label: "Сегодня" },
  { value: "week", label: "Неделя" },
  { value: "month", label: "Месяц" },
  { value: "all", label: "Всё время" },
] as const;

function share(part: number, whole: number): string {
  if (whole <= 0) return "нет";
  return `${Math.round((part / whole) * 100)}%`;
}

function width(part: number, whole: number): string {
  if (whole <= 0 || part <= 0) return "0%";
  return `${Math.max(4, Math.round((part / whole) * 100))}%`;
}

function formatReasons(map: Record<string, number> | undefined): string {
  const entries = Object.entries(map ?? {});
  return entries.length > 0 ? entries.map(([k, v]) => `${k}: ${v}`).join(", ") : "нет";
}

function Bars({
  title,
  rows,
}: {
  title: string;
  rows: { label: string; value: string; amount: number; tone: string; note: string }[];
}) {
  const max = Math.max(0, ...rows.map((row) => row.amount));
  return (
    <section aria-label={title} className="rounded-card border border-line bg-card p-4">
      <h2 className="text-lg font-semibold">{title}</h2>
      <ul className="mt-4 grid gap-4">
        {rows.map((row) => (
          <li key={row.label}>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-sm font-semibold">{row.label}</span>
              <span className="text-lg font-semibold">{row.value}</span>
            </div>
            <div className="mt-2 h-3 overflow-hidden rounded-full bg-raised">
              <div className={`h-full rounded-full ${row.tone}`} style={{ width: width(row.amount, max) }} />
            </div>
            <p className="mt-1 text-sm text-muted">{row.note}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Funnel({ layout }: { layout: Layout }) {
  const [period, setPeriod] = useState("all");
  const { data, error } = useAdminResource("/api/admin/funnel", { period });
  const select = (
    <Select aria-label="Период" className={toolbarSelect} value={period} options={PERIODS} onChange={setPeriod} />
  );
  if (!data) {
    return layout(
      <div className={pagePad}>
        {error ? <ErrorText>{error}</ErrorText> : <p className="text-muted" role="status">Загружаем…</p>}
      </div>,
      { toolbar: select },
    );
  }
  const previewCost = data.preview_routerai_cost_kopecks ?? 0;
  const paidCost = data.paid_routerai_cost_kopecks ?? Math.max(0, data.routerai_cost_kopecks - previewCost);

  return layout(
    <section aria-label="Посещения" className={pagePad}>
      <div className="rounded-card border border-line bg-ink p-5 text-paper">
        <p className="text-sm opacity-80">Чистыми после налога, комиссии и RouterAI</p>
        <p className="mt-2 text-4xl font-semibold">{money(data.net_kopecks)}</p>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Bars
          title="Люди"
          rows={[
            { label: "Зашли на сайт", value: String(data.site), amount: data.site, tone: "bg-accent", note: "уникальные посетители" },
            { label: "Открыли загрузку фото", value: String(data.upload_page), amount: data.upload_page, tone: "bg-accent-2", note: `${share(data.upload_page, data.site)} от зашедших` },
            { label: "Загрузили фото", value: String(data.uploaded), amount: data.uploaded, tone: "bg-yellow", note: `${share(data.uploaded, data.upload_page)} от открывших загрузку` },
            { label: "Не загрузили фото", value: String(data.not_uploaded), amount: data.not_uploaded, tone: "bg-lilac", note: "открыли загрузку и фото не прислали" },
            { label: "Зарегистрировались", value: String(data.registered), amount: data.registered, tone: "bg-sky", note: "аккаунты с почтой" },
            { label: "Отказ проверки фото", value: String(data.photo_rejected ?? 0), amount: data.photo_rejected ?? 0, tone: "bg-peach", note: `причины: ${formatReasons(data.photo_reject_reasons)}` },
            { label: "Мини-разбор запущен", value: String(data.free_preview_started ?? 0), amount: data.free_preview_started ?? 0, tone: "bg-sky", note: `${share(data.free_preview_started ?? 0, data.uploaded)} от загрузивших` },
            { label: "Мини-разбор готов", value: String(data.free_preview_ready ?? 0), amount: data.free_preview_ready ?? 0, tone: "bg-mint", note: `лимит сработал: ${data.free_preview_limited ?? 0}` },
            { label: "Дождались фото мини-разбора", value: String(data.free_preview_image_viewed ?? 0), amount: data.free_preview_image_viewed ?? 0, tone: "bg-mint", note: `${share(data.free_preview_image_viewed ?? 0, data.free_preview_ready ?? 0)} от готовых проб` },
            { label: "С пробы на оплату", value: String(data.free_preview_to_pay ?? 0), amount: data.free_preview_to_pay ?? 0, tone: "bg-yellow", note: `${share(data.free_preview_to_pay ?? 0, data.free_preview_ready ?? 0)} от готовых проб` },
            { label: "Открыли шаг оплаты", value: String(data.pay_step_opened ?? 0), amount: data.pay_step_opened ?? 0, tone: "bg-lilac", note: `${share(data.pay_step_opened ?? 0, data.uploaded)} от загрузивших` },
            { label: "Ошибки формы оплаты", value: String(data.checkout_validation_errors ?? 0), amount: data.checkout_validation_errors ?? 0, tone: "bg-peach", note: `причины: ${formatReasons(data.checkout_validation_error_reasons)}` },
            { label: "Нажали «Оплатить»", value: String(data.pay_button_clicked ?? 0), amount: data.pay_button_clicked ?? 0, tone: "bg-accent-2", note: `${share(data.pay_button_clicked ?? 0, data.pay_step_opened ?? 0)} от открывших оплату` },
            { label: "Создали заказ", value: String(data.order_created ?? 0), amount: data.order_created ?? 0, tone: "bg-sky", note: `перешли в Robokassa: ${data.payment_url_issued ?? 0}` },
            { label: "Оплатили (за период)", value: String(data.paid_users_period ?? data.paid_users), amount: data.paid_users_period ?? data.paid_users, tone: "bg-mint", note: `оплаченных заказов: ${data.paid_orders_period ?? 0} · когорта новых: ${data.paid_users} (${share(data.paid_users, data.registered)})` },
            { label: "Заказы без подтверждённой оплаты", value: String(data.unpaid_orders_period ?? 0), amount: data.unpaid_orders_period ?? 0, tone: "bg-peach", note: "созданы за период без успешного платежа" },
            { label: "Скачали PDF", value: String(data.pdf_downloaded ?? 0), amount: data.pdf_downloaded ?? 0, tone: "bg-yellow", note: "уникальные посетители" },
          ]}
        />
        <Bars
          title="Деньги"
          rows={[
            { label: "Выручка", value: money(data.revenue_kopecks), amount: data.revenue_kopecks, tone: "bg-accent", note: "успешные оплаты минус возвраты, без бесплатных разборов" },
            { label: "Налог НПД 4%", value: money(data.tax_kopecks), amount: data.tax_kopecks, tone: "bg-peach", note: "4% с оплат от физлиц" },
            { label: "Комиссия Robokassa 3,4%", value: money(data.robokassa_fee_kopecks), amount: data.robokassa_fee_kopecks, tone: "bg-lilac", note: "карты РФ, тариф для самозанятых" },
            { label: "RouterAI — платные отчёты", value: money(paidCost), amount: paidCost, tone: "bg-sky", note: "генерации полных разборов и видео" },
            { label: "RouterAI — бесплатные превью", value: money(previewCost), amount: previewCost, tone: "bg-yellow", note: "готовые и неудавшиеся пробы с расходом" },
            { label: "RouterAI всего", value: money(data.routerai_cost_kopecks), amount: data.routerai_cost_kopecks, tone: "bg-sky", note: "сумма платных отчётов и бесплатных превью" },
            { label: "Чистыми", value: money(data.net_kopecks), amount: Math.max(0, data.net_kopecks), tone: "bg-mint", note: "выручка минус налог, комиссия и RouterAI" },
          ]}
        />
      </div>
      <p className="mt-4 text-sm text-muted">
        Налог и комиссия посчитаны по ставкам, а не списаны из кабинета. Если в договоре Robokassa другая комиссия или оплата шла через СБП, цифра будет отличаться. Посещения считаем по случайной cookie, они копятся с выкладки счётчика.
      </p>
    </section>,
    { toolbar: select },
  );
}
