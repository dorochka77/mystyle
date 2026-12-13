"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import type { Layout } from "@/features/admin/AdminShell";
import {
  addPartnerPayout,
  createPartner,
  deletePartnerPayout,
  listPartnerPayouts,
  updatePartner,
  type AdminPartner,
  type PartnerPayout,
} from "@/features/admin/admin";
import { DataTable } from "@/features/admin/DataTable";
import { btn, btnGhost, input, pagePad, toolbarSelect } from "@/features/admin/styles";
import { useAdminResource } from "@/features/admin/useAdminResource";
import { SITE_URL } from "@/shared/seo";
import { money } from "@/shared/lib/format";
import { ErrorText } from "@/shared/ui/ErrorText";
import { Select } from "@/shared/ui/Select";
import { formLabel } from "@/shared/ui/styles";

const PERIODS = [
  { value: "today", label: "Сегодня" },
  { value: "week", label: "Неделя" },
  { value: "month", label: "Месяц" },
  { value: "all", label: "Всё время" },
] as const;

export const partnerLink = (slug: string) => `${SITE_URL}/?ref=${slug}`;

/** Сумма в рублях из поля ввода → копейки. null, если ввод не похож на сумму. */
export function toKopecks(text: string): number | null {
  const value = Number(text.trim().replace(",", ".").replace(/\s/g, ""));
  if (!Number.isFinite(value) || value <= 0) return null;
  return Math.round(value * 100);
}

const today = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Moscow" });

function CopyLink({ slug }: { slug: string }) {
  const [state, setState] = useState<"idle" | "done" | "failed">("idle");
  async function copy() {
    try {
      await navigator.clipboard.writeText(partnerLink(slug));
      setState("done");
    } catch {
      setState("failed");
    }
    window.setTimeout(() => setState("idle"), 2000);
  }
  return (
    <button type="button" className={btnGhost} onClick={(e) => { e.stopPropagation(); void copy(); }} aria-label={`Скопировать ссылку ${slug}`}>
      {state === "done" ? "Скопировано" : state === "failed" ? "Не вышло" : "Копировать ссылку"}
    </button>
  );
}

function Totals({ items }: { items: AdminPartner[] }) {
  const sum = (pick: (p: AdminPartner) => number) => items.reduce((acc, p) => acc + pick(p), 0);
  const cards: [string, string][] = [
    ["Клики", String(sum((p) => p.clicks))],
    ["Оплаченные разборы", String(sum((p) => p.orders))],
    ["Начислено", money(sum((p) => p.accrued_kopecks))],
    ["К выплате сейчас", money(sum((p) => p.balance_kopecks))],
  ];
  return (
    <dl className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      {cards.map(([label, value]) => (
        <div key={label} className="rounded-card border border-line bg-card p-4">
          <dt className="text-sm text-muted">{label}</dt>
          <dd className="mt-2 text-2xl font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function CreateForm({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [percent, setPercent] = useState("50");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const r = await createPartner({ name: name.trim(), slug: slug.trim().toLowerCase(), percent: Number(percent), note: note.trim() });
    setBusy(false);
    if (r.ok) onDone();
    else setError(r.message);
  }
  const valid = name.trim() !== "" && /^[a-z0-9][a-z0-9-]{0,39}$/.test(slug.trim().toLowerCase()) && Number.isInteger(Number(percent)) && Number(percent) >= 0 && Number(percent) <= 100;
  return (
    <form onSubmit={(e) => void submit(e)} aria-label="Новый партнёр" className="grid gap-3 rounded-card border border-line bg-card p-4 sm:grid-cols-2">
      <label className={formLabel}>
        Имя блогера
        <input className={input} value={name} maxLength={120} placeholder="Аня, @itssmeann" onChange={(e) => setName(e.target.value)} />
      </label>
      <label className={formLabel}>
        Адрес ссылки (латиница)
        <input className={input} value={slug} maxLength={40} placeholder="anya" onChange={(e) => setSlug(e.target.value)} />
      </label>
      <label className={formLabel}>
        Процент блогеру
        <input className={input} inputMode="numeric" value={percent} onChange={(e) => setPercent(e.target.value)} />
      </label>
      <label className={formLabel}>
        Заметка
        <input className={input} value={note} maxLength={500} placeholder="Договорились в директе" onChange={(e) => setNote(e.target.value)} />
      </label>
      {slug.trim() && <p className="text-sm text-muted sm:col-span-2">Ссылка: {partnerLink(slug.trim().toLowerCase())}</p>}
      {error && <ErrorText className="sm:col-span-2">{error}</ErrorText>}
      <div className="flex flex-wrap gap-2 sm:col-span-2">
        <button type="submit" className={btn} disabled={busy || !valid}>Создать</button>
        <button type="button" className={btnGhost} onClick={onCancel}>Отмена</button>
      </div>
    </form>
  );
}

function PartnerDetail({ partner, onChanged }: { partner: AdminPartner; onChanged: () => void }) {
  const [name, setName] = useState(partner.name);
  const [percent, setPercent] = useState(String(partner.percent));
  const [note, setNote] = useState(partner.note);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [payouts, setPayouts] = useState<PartnerPayout[] | null>(null);
  const [payoutsError, setPayoutsError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [amount, setAmount] = useState("");
  const [paidOn, setPaidOn] = useState(today);
  const [payNote, setPayNote] = useState("");
  const [payError, setPayError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let current = true;
    void listPartnerPayouts(partner.id).then((r) => {
      if (!current) return;
      if (r.ok) { setPayouts(r.data); setPayoutsError(null); }
      else setPayoutsError(r.message);
    });
    return () => { current = false; };
  }, [partner.id, version]);

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setSaveError(null);
    setSaved(false);
    const r = await updatePartner(partner.id, { name: name.trim(), percent: Number(percent), note: note.trim() });
    setBusy(false);
    if (r.ok) { setSaved(true); onChanged(); } else setSaveError(r.message);
  }

  async function toggle() {
    setBusy(true);
    setSaveError(null);
    const r = await updatePartner(partner.id, { is_active: !partner.is_active });
    setBusy(false);
    if (r.ok) onChanged(); else setSaveError(r.message);
  }

  async function pay(e: FormEvent) {
    e.preventDefault();
    const kopecks = toKopecks(amount);
    if (kopecks === null) { setPayError("Впишите сумму больше нуля, например 1500."); return; }
    setBusy(true);
    setPayError(null);
    const r = await addPartnerPayout(partner.id, { amount_kopecks: kopecks, paid_on: paidOn, note: payNote.trim() });
    setBusy(false);
    if (!r.ok) { setPayError(r.message); return; }
    setAmount("");
    setPayNote("");
    setVersion((v) => v + 1);
    onChanged();
  }

  async function remove(id: string) {
    setBusy(true);
    setPayError(null);
    const r = await deletePartnerPayout(partner.id, id);
    setBusy(false);
    if (!r.ok) { setPayError(r.message); return; }
    setVersion((v) => v + 1);
    onChanged();
  }

  const stats: [string, string][] = [
    ["Клики", String(partner.clicks)],
    ["Оплаченные разборы", String(partner.orders)],
    ["Выручка", money(partner.revenue_kopecks)],
    ["Начислено", money(partner.accrued_kopecks)],
    ["Выплачено", money(partner.paid_kopecks)],
    ["К выплате сейчас", money(partner.balance_kopecks)],
  ];

  return (
    <section aria-label={`Партнёр ${partner.name}`} className={pagePad}>
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-section font-semibold break-words">{partner.name}</h2>
        <span className="text-sm text-muted">{partner.is_active ? "Ссылка работает" : "Отключён: ничего не засчитывается"}</span>
      </div>
      <p className="mt-2 text-sm break-all text-muted">{partnerLink(partner.slug)}</p>
      <div className="mt-2"><CopyLink slug={partner.slug} /></div>
      <dl className="mt-5 grid grid-cols-2 gap-3 xl:grid-cols-3">
        {stats.map(([label, value]) => (
          <div key={label} className="rounded-card border border-line bg-card p-4">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="mt-1 text-xl font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-xs text-muted">Клики, разборы и выручка по выбранному периоду. «К выплате» считается за всё время: начислено минус выплачено.</p>

      <h3 className="mt-8 font-semibold">Отметить выплату</h3>
      <p className="mt-1 text-sm text-muted">Деньги вы переводите сами, здесь только запись. Больше суммы «к выплате» отметить нельзя.</p>
      <form onSubmit={(e) => void pay(e)} aria-label="Отметить выплату" className="mt-3 grid gap-3 sm:grid-cols-3">
        <label className={formLabel}>
          Сумма, ₽
          <input className={input} inputMode="decimal" value={amount} placeholder={String(Math.floor(partner.balance_kopecks / 100))} onChange={(e) => setAmount(e.target.value)} />
        </label>
        <label className={formLabel}>
          Дата
          <input className={input} type="date" value={paidOn} onChange={(e) => setPaidOn(e.target.value)} />
        </label>
        <label className={formLabel}>
          Заметка
          <input className={input} value={payNote} maxLength={300} placeholder="Перевёл по СБП" onChange={(e) => setPayNote(e.target.value)} />
        </label>
        <div className="sm:col-span-3">
          <button type="submit" className={btn} disabled={busy || !amount.trim() || !paidOn}>Отметить выплату</button>
        </div>
        {payError && <ErrorText className="sm:col-span-3">{payError}</ErrorText>}
      </form>

      <h3 className="mt-8 font-semibold">История выплат</h3>
      {payoutsError && <ErrorText className="mt-2">{payoutsError}</ErrorText>}
      {!payouts && !payoutsError && <p className="mt-2 text-muted" role="status">Загружаем…</p>}
      {payouts && payouts.length === 0 && <p className="mt-2 text-muted">Выплат пока нет.</p>}
      {payouts && payouts.length > 0 && (
        <ul className="mt-2 divide-y divide-line border-y border-line">
          {payouts.map((p) => (
            <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
              <span>
                <span className="font-semibold">{money(p.amount_kopecks)}</span>
                <span className="text-muted"> · {new Date(p.paid_on + "T00:00:00").toLocaleDateString("ru-RU")}{p.note ? ` · ${p.note}` : ""}</span>
              </span>
              <button type="button" className={btnGhost} disabled={busy} onClick={() => void remove(p.id)} aria-label={`Удалить выплату ${money(p.amount_kopecks)}`}>Удалить запись</button>
            </li>
          ))}
        </ul>
      )}

      <h3 className="mt-8 font-semibold">Настройки партнёра</h3>
      <form onSubmit={(e) => void save(e)} aria-label="Настройки партнёра" className="mt-3 grid gap-3 sm:grid-cols-2">
        <label className={formLabel}>
          Имя
          <input className={input} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className={formLabel}>
          Процент блогеру (для новых заказов)
          <input className={input} inputMode="numeric" value={percent} onChange={(e) => setPercent(e.target.value)} />
        </label>
        <label className={`${formLabel} sm:col-span-2`}>
          Заметка
          <input className={input} value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
        </label>
        <div className="flex flex-wrap items-center gap-2 sm:col-span-2">
          <button type="submit" className={btn} disabled={busy || !name.trim()}>Сохранить</button>
          <button type="button" className={btnGhost} disabled={busy} onClick={() => void toggle()}>
            {partner.is_active ? "Отключить партнёра" : "Включить партнёра"}
          </button>
          {saved && <span className="text-sm text-muted" role="status">Сохранено</span>}
        </div>
        {saveError && <ErrorText className="sm:col-span-2">{saveError}</ErrorText>}
      </form>
    </section>
  );
}

/** Партнёрские ссылки блогеров: таблица, создание, выплаты. */
export function Partners({ layout }: { layout: Layout }) {
  const [period, setPeriod] = useState("all");
  const [reload, setReload] = useState(0);
  const [creating, setCreating] = useState(false);
  const [openId, setOpenId] = useState<number | null>(null);
  const fresh = useAdminResource("/api/admin/partners", { period }, reload);
  // При перезагрузке после правки показываем прежние данные, чтобы открытая карточка не мигала.
  const last = useRef<typeof fresh.data>(null);
  if (fresh.data) last.current = fresh.data;
  else if (last.current && last.current.period !== period) last.current = null;
  const data = fresh.data ?? last.current;
  const error = fresh.error;
  const refresh = () => setReload((n) => n + 1);
  const opened = data?.items.find((p) => p.id === openId) ?? null;

  const toolbar = opened ? undefined : (
    <>
      <Select aria-label="Период" className={toolbarSelect} value={period} options={PERIODS} onChange={setPeriod} />
      <button type="button" className={btn} onClick={() => setCreating(true)}>Добавить партнёра</button>
    </>
  );
  if (!data) {
    return layout(
      <div className={pagePad}>
        {error ? <ErrorText>{error}</ErrorText> : <p className="text-muted" role="status">Загружаем…</p>}
      </div>,
      { toolbar },
    );
  }
  if (opened) {
    return layout(<PartnerDetail key={opened.id} partner={opened} onChanged={refresh} />, {
      back: () => setOpenId(null),
      title: "Партнёр",
    });
  }
  return layout(
    <section aria-label="Партнёры">
      <div className={pagePad}>
        <p className="mb-4 max-w-prose text-sm text-muted">
          Личная ссылка блогера ведёт на сайт и запоминается на 30 дней. Блогеру идёт процент с каждого оплаченного разбора. Бесплатные разборы и доплата «Образ в других цветах» не считаются.
        </p>
        {creating && (
          <div className="mb-4">
            <CreateForm onDone={() => { setCreating(false); refresh(); }} onCancel={() => setCreating(false)} />
          </div>
        )}
        <Totals items={data.items} />
      </div>
      <DataTable
        rows={data.items}
        rowKey={(p) => String(p.id)}
        empty="Партнёров пока нет. Нажмите «Добавить партнёра»."
        onOpen={(p) => setOpenId(p.id)}
        openLabel={(p) => `Открыть партнёра ${p.name}`}
        columns={[
          { key: "name", label: "Партнёр", cell: (p) => (
            <span>
              <span className="font-semibold">{p.name}</span>
              <span className="block text-xs text-muted">{p.slug} · {p.percent}%{p.is_active ? "" : " · отключён"}</span>
            </span>
          ) },
          { key: "link", label: "Ссылка", cell: (p) => <CopyLink slug={p.slug} /> },
          { key: "clicks", label: "Клики", cell: (p) => p.clicks },
          { key: "orders", label: "Оплаты", cell: (p) => p.orders },
          { key: "revenue", label: "Выручка", cell: (p) => money(p.revenue_kopecks) },
          { key: "accrued", label: "Начислено", cell: (p) => money(p.accrued_kopecks) },
          { key: "paid", label: "Выплачено", cell: (p) => money(p.paid_kopecks) },
          { key: "balance", label: "К выплате", cell: (p) => <strong>{money(p.balance_kopecks)}</strong> },
        ]}
      />
    </section>,
    { toolbar },
  );
}
