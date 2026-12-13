import type { KeyboardEvent, ReactNode } from "react";
import { btnGhost, edgeX } from "@/features/admin/styles";

type Column<T> = { key: string; label: string; cell: (row: T) => ReactNode };

const cellX = "px-3 first:pl-page-gutter last:pr-page-gutter lg:first:pl-8 lg:last:pr-8";

/**
 * Таблица админки во всю ширину контента, без внешних отступов. На телефоне строки
 * превращаются в список «подпись — значение». onOpen делает строку кликабельной.
 */
export function DataTable<T>({ rows, columns, rowKey, empty, onOpen, openLabel }: {
  rows: T[]; columns: Column<T>[]; rowKey: (row: T) => string; empty: string;
  onOpen?: (row: T) => void; openLabel?: (row: T) => string;
}) {
  if (!rows.length) return <p className={`${edgeX} py-6 text-muted`}>{empty}</p>;
  const onKey = (row: T) => (e: KeyboardEvent) => {
    if (onOpen && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      onOpen(row);
    }
  };
  return <>
    <ul className="divide-y divide-line border-b border-line md:hidden">
      {rows.map((row) => {
        const body = <dl className="grid gap-1 text-sm">
          {columns.map((c) => <div key={c.key} className="flex justify-between gap-4">
            {c.label && <dt className="flex-none text-muted">{c.label}</dt>}
            <dd className="min-w-0 text-right break-words">{c.cell(row)}</dd>
          </div>)}
        </dl>;
        return <li key={rowKey(row)}>
          {onOpen
            // Кнопка открытия лежит под содержимым, а не оборачивает его: в ячейке может быть
            // своя кнопка (например, «Копировать ссылку»), а button внутри button ломает гидратацию.
            ? <div className={`${edgeX} relative py-3 text-left hover:bg-card`}>
              <button type="button" aria-label={openLabel?.(row)} className="absolute inset-0 w-full" onClick={() => onOpen(row)} />
              <div onClick={() => onOpen(row)} className="pointer-events-none relative [&_a]:pointer-events-auto [&_button]:pointer-events-auto [&_input]:pointer-events-auto [&_select]:pointer-events-auto">{body}</div>
            </div>
            : <div className={`${edgeX} py-3`}>{body}</div>}
        </li>;
      })}
    </ul>
    <div role="region" aria-label="Таблица с горизонтальной прокруткой" tabIndex={0} className="table-scroll hidden overflow-x-auto border-b border-line md:block">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-line bg-card text-muted"><tr>
          {columns.map((c) => <th key={c.key} scope="col" className={`${cellX} py-2.5 font-semibold whitespace-nowrap`}>{c.label}</th>)}
        </tr></thead>
        <tbody>{rows.map((row) => <tr
          key={rowKey(row)}
          className={`border-b border-line last:border-0 ${onOpen ? "cursor-pointer hover:bg-card focus-visible:bg-card" : ""}`}
          onClick={onOpen ? () => onOpen(row) : undefined}
          onKeyDown={onOpen ? onKey(row) : undefined}
          tabIndex={onOpen ? 0 : undefined}
          aria-label={onOpen ? openLabel?.(row) : undefined}
        >
          {columns.map((c) => <td key={c.key} className={`${cellX} py-3 align-middle`}>{c.cell(row)}</td>)}
        </tr>)}</tbody>
      </table>
    </div>
  </>;
}

export function Pagination({ offset, limit, total, onChange }: { offset: number; limit: number; total: number; onChange: (offset: number) => void }) {
  if (total <= limit) return null;
  return <div className={`${edgeX} flex flex-wrap items-center justify-between gap-3 py-4 text-sm`}>
    <p className="text-muted">{`${offset + 1}–${Math.min(offset + limit, total)} из ${total}`}</p>
    <div className="flex gap-2">
      <button className={btnGhost} disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>Назад</button>
      <button className={btnGhost} disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>Далее</button>
    </div>
  </div>;
}

/** Короткий ID для таблиц: первые 8 символов UUID, полный — в подсказке. */
export function ShortId({ id }: { id: string | number }) {
  const s = String(id);
  return <span title={s} className="font-mono text-xs text-muted">{s.length > 8 ? s.slice(0, 8) : s}</span>;
}
