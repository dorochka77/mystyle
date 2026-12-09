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
  const cards = [
    ["Зашли на сайт", String(data.site), "уникальные посетители"],
    ["Открыли загрузку фото", String(data.upload_page), `${share(data.upload_page, data.site)} от зашедших`],
    ["Загрузили фото", String(data.uploaded), `${share(data.uploaded, data.upload_page)} от открывших загрузку`],
    ["Не загрузили фото", String(data.not_uploaded), "открыли загрузку и фото не прислали"],
    ["Зарегистрировались", String(data.registered), "аккаунты с почтой"],
    ["Оплатили", String(data.paid_users), `${share(data.paid_users, data.registered)} от зарегистрированных`],
    ["Выручка", money(data.revenue_kopecks), "успешные оплаты, без бесплатных разборов"],
  ] as const;
  return layout(
    <section aria-label="Посещения" className={pagePad}>
      <dl className="grid gap-3 sm:grid-cols-2">
        {cards.map(([label, value, note]) => (
          <div key={label} className="rounded-card border border-line bg-card p-4">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="mt-2 text-3xl font-semibold">{value}</dd>
            <p className="mt-1 text-sm text-muted">{note}</p>
          </div>
        ))}
      </dl>
      <p className="mt-4 text-sm text-muted">
        Считаем людей по случайной cookie в их браузере, без фото и без почты. Цифры копятся с момента, когда счётчик появится на сайте.
      </p>
    </section>,
    { toolbar: select },
  );
}
