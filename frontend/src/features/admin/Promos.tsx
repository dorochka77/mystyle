"use client";

import { useState, type FormEvent } from "react";
import type { Layout } from "@/features/admin/AdminShell";
import {
  createPromo,
  updatePromo,
  type AdminPromo,
} from "@/features/admin/admin";
import { DataTable } from "@/features/admin/DataTable";
import { btn, btnGhost, input, pagePad } from "@/features/admin/styles";
import { useAdminResource } from "@/features/admin/useAdminResource";
import { ErrorText } from "@/shared/ui/ErrorText";
import { formLabel } from "@/shared/ui/styles";

const inlineLayout: Layout = (content, options) => (
  <>
    {options?.toolbar}
    {content}
  </>
);

function CreateForm({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const [price, setPrice] = useState("149");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const normalized = code.trim().toUpperCase();
  const priceRub = Number(price);
  const valid =
    /^[A-Z0-9][A-Z0-9-]{1,31}$/.test(normalized) &&
    Number.isInteger(priceRub) &&
    priceRub >= 1;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const r = await createPromo({ code: normalized, note: note.trim(), price_rub: priceRub });
    setBusy(false);
    if (r.ok) onDone();
    else setError(r.message);
  }

  return (
    <form
      onSubmit={(e) => void submit(e)}
      aria-label="Новый промокод"
      className={`${pagePad} grid gap-3 sm:grid-cols-3`}
    >
      <label className={formLabel}>
        Промокод
        <input
          className={input}
          value={code}
          maxLength={32}
          placeholder="INSTA"
          onChange={(e) => setCode(e.target.value)}
        />
      </label>
      <label className={formLabel}>
        Цена по промокоду, ₽
        <input
          className={input}
          inputMode="numeric"
          value={price}
          onChange={(e) => setPrice(e.target.value)}
        />
      </label>
      <label className={formLabel}>
        Заметка
        <input
          className={input}
          value={note}
          maxLength={200}
          placeholder="Для Threads"
          onChange={(e) => setNote(e.target.value)}
        />
      </label>
      {error && (
        <div className="sm:col-span-3">
          <ErrorText>{error}</ErrorText>
        </div>
      )}
      <div className="flex flex-wrap gap-2 sm:col-span-3">
        <button type="submit" className={btn} disabled={busy || !valid}>
          Создать
        </button>
        <button type="button" className={btnGhost} onClick={onCancel}>
          Отмена
        </button>
      </div>
    </form>
  );
}

export function Promos({ layout = inlineLayout }: { layout?: Layout }) {
  const [reload, setReload] = useState(0);
  const [creating, setCreating] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const { data, error } = useAdminResource("/api/admin/promo-codes", {}, reload);
  const items = (data ?? []) as AdminPromo[];

  async function toggle(row: AdminPromo) {
    setBusyId(row.id);
    setActionError(null);
    const r = await updatePromo(row.id, { is_active: !row.is_active });
    setBusyId(null);
    if (r.ok) setReload((n) => n + 1);
    else setActionError(r.message);
  }

  return layout(
    <section aria-label="Промокоды">
      {creating && (
        <CreateForm
          onDone={() => {
            setCreating(false);
            setReload((n) => n + 1);
          }}
          onCancel={() => setCreating(false)}
        />
      )}
      {actionError && (
        <div className={pagePad}>
          <ErrorText>{actionError}</ErrorText>
        </div>
      )}
      {!data ? (
        <div className={pagePad}>
          {error ? <ErrorText>{error}</ErrorText> : <p className="text-muted">Загружаем…</p>}
        </div>
      ) : (
        <DataTable
          rows={items}
          rowKey={(row) => row.id}
          empty="Промокодов пока нет."
          columns={[
            { key: "code", label: "Промокод", cell: (row) => row.code },
            { key: "price", label: "Цена", cell: (row) => `${row.price_rub} ₽` },
            { key: "note", label: "Заметка", cell: (row) => row.note || "—" },
            { key: "paid", label: "Оплат", cell: (row) => row.paid_orders },
            {
              key: "status",
              label: "Статус",
              cell: (row) => (row.is_active ? "Включён" : "Выключен"),
            },
            {
              key: "toggle",
              label: "",
              cell: (row) => (
                <button
                  type="button"
                  className={btnGhost}
                  disabled={busyId === row.id}
                  onClick={(e) => {
                    e.stopPropagation();
                    void toggle(row);
                  }}
                >
                  {row.is_active ? "Выключить" : "Включить"}
                </button>
              ),
            },
          ]}
        />
      )}
    </section>,
    {
      toolbar: (
        <button type="button" className={btn} onClick={() => setCreating(true)}>
          Новый промокод
        </button>
      ),
      meta: data ? String(items.length) : undefined,
    },
  );
}
