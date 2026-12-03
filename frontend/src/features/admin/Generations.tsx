"use client";
import type { Layout } from "@/features/admin/AdminShell";
import { DataTable, Pagination } from "@/features/admin/DataTable";
import { GenerationDetail } from "@/features/admin/GenerationDetail";
import { btnGhost, pagePad, toolbarInput, toolbarSelect } from "@/features/admin/styles";
import { useAdminResource } from "@/features/admin/useAdminResource";
import { ErrorText } from "@/shared/ui/ErrorText";
import { Select } from "@/shared/ui/Select";
import { generationAmountLabel, generationBuyerLabel } from "@/features/admin/GenerationCard";
import { generationStatusLabel } from "@/features/order/status";
import { moscowDateTime } from "@/shared/lib/format";
import { useState } from "react";

const PAGE_SIZE = 20;

const STATUSES = [
  { value: "", label: "Все состояния" },
  ...["queued", "submitting", "running", "succeeded", "failed", "submission_unknown"].map((s) => ({
    value: s,
    label: generationStatusLabel(s),
  })),
];

function Notice({ error }: { error: string | null }) {
  return error ? <ErrorText>{error}</ErrorText> : <p className="text-muted" role="status">Загружаем…</p>;
}

/** История генераций: компактная таблица, карточка с роликом и входными фото — по клику. */
export function Generations({ layout }: { layout: Layout }) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [openId, setOpenId] = useState<string | null>(null);
  const { data, error } = useAdminResource("/api/admin/generations", {
    search: query,
    status,
    limit: String(PAGE_SIZE),
    offset: String(offset),
  });

  if (openId) {
    return layout(<GenerationDetail orderId={openId} />, {
      back: () => setOpenId(null),
      title: "Генерация",
    });
  }

  return layout(
    <section aria-label="История генераций">
      {!data ? (
        <div className={pagePad}><Notice error={error} /></div>
      ) : (
        <>
          <DataTable
            rows={data.items}
            rowKey={(item) => item.id}
            empty="Генераций не найдено."
            onOpen={(item) => setOpenId(item.id)}
            openLabel={(item) => `Открыть генерацию ${item.template}`}
            columns={[
              { key: "created", label: "Дата", cell: (item) => moscowDateTime(item.created_at) },
              {
                key: "email",
                label: "Покупатель",
                cell: (item) => <span className="break-all">{generationBuyerLabel(item.source, item.email)}</span>,
              },
              { key: "template", label: "Товар", cell: (item) => item.template },
              {
                key: "status",
                label: "Статус",
                cell: (item) => generationStatusLabel(item.status),
              },
              { key: "amount", label: "Сумма", cell: (item) => generationAmountLabel(item.source, item.amount_kopecks) },
            ]}
          />
          <Pagination {...data} onChange={setOffset} />
        </>
      )}
    </section>,
    {
      title: "История генераций",
      meta: data ? String(data.total) : undefined,
      toolbar: (
        <form
          role="search"
          className="flex w-full flex-wrap items-center gap-2 lg:w-auto"
          onSubmit={(event) => {
            event.preventDefault();
            setQuery(search.trim());
            setOffset(0);
          }}
        >
          <input
            aria-label="Поиск по почте или названию"
            placeholder="Почта или название"
            className={toolbarInput}
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            maxLength={254}
          />
          <Select
            aria-label="Состояние генерации"
            className={toolbarSelect}
            value={status}
            options={STATUSES}
            onChange={(next) => {
              setStatus(next);
              setOffset(0);
            }}
          />
          <button className={btnGhost}>Найти</button>
        </form>
      ),
    },
  );
}
