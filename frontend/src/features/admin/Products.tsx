"use client";
/* eslint-disable @next/next/no-img-element -- кадры из админки, за cookie */
import { StatusBadge } from "@/shared/ui/StatusBadge";
import { ConfirmPanel } from "@/features/admin/ConfirmPanel";
import { ResultMedia } from "@/shared/ui/ResultMedia";
import { ErrorText } from "@/shared/ui/ErrorText";
import { Switch } from "@/shared/ui/Switch";
import { dangerOutlineButton, formLabel, formNote } from "@/shared/ui/styles";
import type { Layout } from "@/features/admin/AdminShell";
import { DataTable, Pagination } from "@/features/admin/DataTable";
import { moscowDateTime } from "@/shared/lib/format";

import { Select } from "@/shared/ui/Select";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  createCategory,
  deleteCategory,
  deleteProduct,
  deleteRun,
  listCategories,
  templateFromProduct,
  makeSocialCarousel,
  makeSocialVideo,
  type SocialCarouselSlide,
  rub,
  studioState,
  updateCategory,
  updateProduct,
  type AdminCategory,
  type AdminProduct,
  type StudioRun,
  type ProductPatch,
} from "@/features/admin/admin";
import { ProductCheck } from "@/features/admin/ProductCheck";
import { RunMedia } from "@/features/admin/RunMedia";
import { DownloadLink } from "@/features/admin/DownloadLink";
import { downloadUrl } from "@/features/admin/admin";
import { copyToClipboard } from "@/features/share/share";
import {
  isActive,
  runProblem,
  productCost,
  productRows,
  PRODUCT_STATUS,
  type ProductRow,
  type ProductStatus,
} from "@/features/admin/runs";
import { btn, btnGhost, input, pagePad, toolbarInput, toolbarSelect } from "@/features/admin/styles";

const STATUS_FILTERS = [
  { value: "", label: "Все статусы" },
  ...(Object.keys(PRODUCT_STATUS) as ProductStatus[]).map((k) => ({ value: k, label: PRODUCT_STATUS[k].label })),
];

function Status({ status }: { status: ProductStatus }) {
  const { label, tone } = PRODUCT_STATUS[status];
  return (
    <StatusBadge tone={tone} compact>
      {label}
    </StatusBadge>
  );
}

const rowTitle = (row: ProductRow) => (row.kind === "product" ? row.product.title : row.run.title || "Без названия");


type Showcase = {
  title: string;
  description: string;
  price_rub: number;
  sort_order: number;
  is_active: boolean;
  category_id: number | null;
};

function showcase(s: AdminProduct): Showcase {
  return {
    title: s.title,
    description: s.description,
    price_rub: s.price_rub,
    sort_order: s.sort_order,
    is_active: s.is_active,
    category_id: s.category_id ?? null,
  };
}

const VIDEO_PAGE = 20;

function CategoryManager({
  categories,
  products,
  onChanged,
}: {
  categories: AdminCategory[];
  products: AdminProduct[];
  onChanged: () => Promise<void>;
}) {
  type CategoryDraft = { name: string; slug: string; kind: "video" | "photo"; sort_order: number };
  const empty: CategoryDraft = { name: "", slug: "", kind: "video", sort_order: 0 };
  const [draft, setDraft] = useState<CategoryDraft>(empty);
  const [editId, setEditId] = useState<number | "new" | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<AdminCategory | null>(null);

  function openNew() {
    setDraft(empty);
    setMsg(null);
    setConfirm(null);
    setEditId("new");
  }
  function openEdit(category: AdminCategory) {
    setDraft({ name: category.name, slug: category.slug, kind: category.kind, sort_order: category.sort_order });
    setMsg(null);
    setConfirm(null);
    setEditId(category.id);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMsg(null);
    const body = {
      name: draft.name.trim(),
      slug: draft.slug.trim(),
      kind: draft.kind,
      sort_order: draft.sort_order,
    };
    const r =
      editId === "new"
        ? await createCategory(body)
        : editId !== null
          ? await updateCategory(editId, body)
          : null;
    setBusy(false);
    if (!r) return;
    if (!r.ok) return setMsg(r.message);
    setEditId(null);
    await onChanged();
  }

  async function remove(category: AdminCategory) {
    setBusy(true);
    setMsg(null);
    const r = await deleteCategory(category.id);
    setBusy(false);
    if (!r.ok) return setMsg(r.message);
    setConfirm(null);
    await onChanged();
  }

  if (confirm) {
    return (
      <section aria-label="Категории витрины" className={pagePad}>
        <ConfirmPanel
          title={`Удалить категорию «${confirm.name}»?`}
          confirmLabel="Удалить"
          busy={busy}
          onConfirm={() => void remove(confirm)}
          onClose={() => setConfirm(null)}
        >
          Товары этой категории не удалятся, но на витрине лента пропадёт, пока им не назначат другую категорию.
        </ConfirmPanel>
        {msg && <ErrorText className="mt-2">{msg}</ErrorText>}
      </section>
    );
  }

  if (editId !== null) {
    return (
      <section aria-label="Категории витрины" className={pagePad}>
        <form className="grid max-w-xl gap-3" onSubmit={(event) => void save(event)}>
          <h2 className="font-semibold">{editId === "new" ? "Новая категория" : "Изменить категорию"}</h2>
          <label className={formLabel}>
            Название
            <input
              className={input}
              value={draft.name}
              maxLength={120}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            />
          </label>
          <label className={formLabel}>
            Вкладка
            <Select
              aria-label="Вкладка"
              className={input}
              value={draft.kind}
              options={[
                { value: "video", label: "Видео" },
                { value: "photo", label: "Фото" },
              ]}
              onChange={(kind) => setDraft({ ...draft, kind: kind === "photo" ? "photo" : "video" })}
            />
          </label>
          <label className={formLabel}>
            Адрес ленты
            <input
              className={input}
              value={draft.slug}
              maxLength={64}
              onChange={(e) => setDraft({ ...draft, slug: e.target.value })}
            />
          </label>
          <label className={formLabel}>
            Порядок на главной
            <input
              className={input}
              inputMode="numeric"
              value={draft.sort_order}
              onChange={(e) => setDraft({ ...draft, sort_order: Number(e.target.value.replace(/\D/g, "")) || 0 })}
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="submit" className={btn} disabled={busy || !draft.name.trim() || !draft.slug.trim()}>
              Сохранить
            </button>
            <button type="button" className={btnGhost} disabled={busy} onClick={() => setEditId(null)}>
              Отмена
            </button>
          </div>
          {msg && <ErrorText>{msg}</ErrorText>}
        </form>
      </section>
    );
  }

  return (
    <section aria-label="Категории витрины" className={pagePad}>
      <p className="max-w-prose text-sm text-muted">
        У видео и фото свои категории: на сайте они показываются на разных вкладках. Без
        категории или в пустой категории товар на витрине не виден.
      </p>
      {categories.length === 0 ? (
        <p className="mt-4 text-sm text-muted">Категорий пока нет.</p>
      ) : (
        <div className="mt-4 grid gap-6">
          {([
            ["video", "Видео"],
            ["photo", "Фото"],
          ] as const).map(([kind, label]) => {
            const items = categories.filter((category) => category.kind === kind);
            if (items.length === 0) return null;
            return (
              <div key={kind}>
                <h3 className="text-sm font-semibold">{label}</h3>
                <ul className="mt-2 grid gap-2">
                  {items.map((category) => {
                    const used = products.some((product) => product.category_id === category.id);
                    return (
                      <li key={category.id} className="flex flex-wrap items-center gap-2">
                        <p className="min-w-40 flex-1">
                          <b className="font-semibold">{category.name}</b>
                          <span className="ml-2 text-sm text-muted">/{category.slug}</span>
                        </p>
                        <button type="button" className={btnGhost} disabled={busy} onClick={() => openEdit(category)}>
                          Изменить
                        </button>
                        <button
                          type="button"
                          className={dangerOutlineButton}
                          disabled={busy || used}
                          onClick={() => setConfirm(category)}
                        >
                          Удалить
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })}
        </div>
      )}
      {msg && <ErrorText className="mt-2">{msg}</ErrorText>}
      <button type="button" className={`${btn} mt-4`} disabled={busy} onClick={openNew}>
        Добавить категорию
      </button>
    </section>
  );
}

/**
 * «Видео» — запечатанные товары (в коде — product). У видео два статуса: «На сайте»
 * и «Выключен»; рядом видны идущие и упавшие генерации шаблонов. Ролик, промпт, рецепт и поля
 * запечатаны; меняются только название, описание, цена, порядок и показ на сайте.
 * «Новый вариант» копирует настройки в новый шаблон.
 */
/** Пример фото или видео с баннером сайта вверху кадра — только этот файл, для публикации в соцсетях. */
function BannerDownload({ productId }: { productId: number }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function download() {
    setBusy(true);
    setError(null);
    const r = await makeSocialVideo(productId);
    setBusy(false);
    if (!r.ok) return setError(r.message);
    window.location.assign(r.data.download_url);
  }
  return (
    <>
      <button type="button" className={btnGhost} disabled={busy} onClick={() => void download()}>
        {busy ? "Клеим баннер… до минуты" : "Скачать с баннером"}
      </button>
      {error && <ErrorText>{error}</ErrorText>}
    </>
  );
}

/** Пять кадров карусели для ТикТока и Инстаграма: каждое фото скачивается отдельно, без архива. */
function CarouselDownload({ productId, slug }: { productId: number; slug: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [slides, setSlides] = useState<SocialCarouselSlide[] | null>(null);
  async function prepare() {
    setBusy(true);
    setError(null);
    const r = await makeSocialCarousel(productId);
    setBusy(false);
    if (!r.ok) return setError(r.message);
    setSlides(r.data.slides);
  }
  async function downloadAll() {
    if (!slides) return;
    for (const slide of slides) {
      const link = document.createElement("a");
      link.href = slide.download_url;
      link.download = `${slug}-${slide.index}.jpg`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      await new Promise((resolve) => window.setTimeout(resolve, 400));
    }
  }
  return (
    <div className="grid gap-2">
      <button type="button" className={btnGhost} disabled={busy} onClick={() => void prepare()}>
        {busy ? "Собираем карусель…" : "Карусель для публикации"}
      </button>
      {error && <ErrorText>{error}</ErrorText>}
      {slides && (
        <div className="grid gap-2">
          <ul className="grid grid-cols-5 gap-2">
            {slides.map((slide) => (
              <li key={slide.index} className="grid gap-1">
                <img
                  src={slide.url}
                  alt={`Кадр ${slide.index}`}
                  className="aspect-portrait w-full rounded-thumb object-cover"
                />
                <DownloadLink href={slide.download_url} label={`Скачать ${slide.index}`} />
              </li>
            ))}
          </ul>
          <button type="button" className={btnGhost} onClick={() => void downloadAll()}>
            Скачать все
          </button>
        </div>
      )}
    </div>
  );
}

/** Полный адрес страницы товара на сайте — для описания поста в соцсетях. */
function CopyProductLink({ slug }: { slug: string }) {
  const [note, setNote] = useState<string | null>(null);
  async function copy() {
    const url = `${window.location.origin}/s/${slug}`;
    const ok = await copyToClipboard(url);
    setNote(ok ? "Ссылка скопирована" : "Не удалось скопировать");
  }
  return (
    <>
      <button type="button" className={btnGhost} onClick={() => void copy()}>
        Скопировать ссылку
      </button>
      {note && (
        <p role="status" className="text-xs text-muted">
          {note}
        </p>
      )}
    </>
  );
}

export function Products({
  layout,
  products,
  openProductId = null,
  onChanged,
  onCreate,
  onVariant,
}: {
  layout: Layout;
  products: AdminProduct[];
  openProductId?: number | null;
  onChanged: () => Promise<void>;
  onCreate: () => void;
  onVariant: (templateId: number) => void;
}) {
  const [selected, setSelected] = useState<number | null>(openProductId);
  const [openRun, setOpenRun] = useState<string | null>(null);
  const [runs, setRuns] = useState<StudioRun[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const known = useRef<Set<string> | null>(null);
  const [filter, setFilter] = useState({ search: "", status: "", kind: "" });
  const [offset, setOffset] = useState(0);
  const [categoriesOpen, setCategoriesOpen] = useState(false);
  const [form, setForm] = useState<Showcase | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [confirmRun, setConfirmRun] = useState(false);
  const [categories, setCategories] = useState<AdminCategory[]>([]);

  const reloadCategories = useCallback(async () => {
    const r = await listCategories();
    if (r.ok && Array.isArray(r.data)) setCategories(r.data);
  }, []);
  useEffect(() => {
    void reloadCategories();
  }, [reloadCategories]);
  useEffect(() => {
    if (openProductId !== null) setSelected(openProductId);
  }, [openProductId]);

  const refresh = useCallback(async () => {
    const r = await studioState();
    if (!r.ok) return setLoadError(r.message);
    setLoadError(null);
    setRuns(r.data.runs);
    // Генерация закончилась видео — подтягиваем список видео.
    const done = r.data.runs.filter((x) => !isActive(x));
    const seen = known.current;
    known.current = new Set(done.map((x) => x.id));
    if (seen && done.some((x) => !seen.has(x.id) && x.product_id !== null)) await onChanged();
  }, [onChanged]);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  const pending = runs.some(isActive);
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(() => void refresh(), 5000);
    return () => clearInterval(t);
  }, [pending, refresh]);

  const rows = productRows(products, runs);
  const search = filter.search.trim().toLowerCase();
  const visible = rows.filter((row) => {
    if (filter.status && filter.status !== row.status) return false;
    if (!rowTitle(row).toLowerCase().includes(search)) return false;
    if (!filter.kind) return true;
    const kind = row.kind === "product" ? row.product.generation.kind : row.run.kind;
    return (kind === "photo" ? "photo" : "video") === filter.kind;
  });
  const pageOffset = Math.min(offset, Math.max(0, visible.length - 1));
  const safeOffset = pageOffset < 0 ? 0 : pageOffset - (pageOffset % VIDEO_PAGE);
  const page = visible.slice(safeOffset, safeOffset + VIDEO_PAGE);
  const run = runs.find((r) => r.id === openRun) ?? null;
  const current = products.find((s) => s.id === selected) ?? null;
  useEffect(() => {
    setForm(current ? showcase(current) : null);
    setMsg(null);
    setSaved(false);
    setConfirm(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id]);

  async function patch(changes: ProductPatch) {
    if (!current) return;
    setBusy(true);
    setMsg(null);
    setSaved(false);
    const r = await updateProduct(current.id, changes);
    setBusy(false);
    if (!r.ok) return setMsg(r.message);
    setForm(showcase(r.data));
    setSaved(true);
    await onChanged();
  }

  async function variant() {
    if (!current) return;
    setBusy(true);
    setMsg(null);
    const r = await templateFromProduct(current.id);
    setBusy(false);
    if (!r.ok) return setMsg(r.message);
    onVariant(r.data.id);
  }

  async function remove() {
    if (!current) return;
    setBusy(true);
    const r = await deleteProduct(current.id);
    setBusy(false);
    setConfirm(false);
    if (!r.ok) return setMsg(r.message);
    setSelected(null);
    await onChanged();
  }

  async function removeRun() {
    if (!run) return;
    setBusy(true);
    setMsg(null);
    const r = await deleteRun(run.id);
    setBusy(false);
    setConfirmRun(false);
    if (!r.ok) return setMsg(r.message);
    setOpenRun(null);
    await refresh();
  }

  if (run)
    return layout(
      <section aria-label="Генерация" className={`${pagePad} grid gap-6 sm:grid-cols-product`}>
        <RunMedia run={run} />
        <div className="grid content-start gap-3 text-sm">
          <p>
            <Status status={isActive(run) ? "generating" : "error"} />
          </p>
          {isActive(run) ? (
            <p>Идёт генерация. Если она удастся, здесь появится выключенное видео — проверите и включите.</p>
          ) : (
            <p className="text-danger">{runProblem(run)}</p>
          )}
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1">
            <dt className="text-muted">Модель</dt>
            <dd className="break-all">{run.model}</dd>
            <dt className="text-muted">Качество и длина</dt>
            <dd>
              {run.resolution} · {run.duration_s} с
            </dd>
            <dt className="text-muted">Расход</dt>
            <dd>{run.cost_rub > 0 ? rub(run.cost_rub) : "не сообщён"}</dd>
            <dt className="text-muted">Запущена</dt>
            <dd>{moscowDateTime(run.created_at)}</dd>
          </dl>
          {run.error && !isActive(run) && <p className="text-xs break-all text-muted">Код ошибки: {run.error}</p>}
          <details>
            <summary className="cursor-pointer font-semibold">Промпт</summary>
            <p className="mt-2 whitespace-pre-wrap">{run.prompt}</p>
          </details>
          {confirmRun && !isActive(run) ? (
            <ConfirmPanel
              title="Удалить эту генерацию?"
              confirmLabel="Удалить насовсем"
              busy={busy}
              onConfirm={() => void removeRun()}
              onClose={() => setConfirmRun(false)}
            >
              Запись об ошибке и файлы этой генерации будут удалены. Шаблон останется.
            </ConfirmPanel>
          ) : (
            <div className="flex flex-wrap gap-2 border-t border-line pt-4">
              {run.template_id !== null && (
                <button type="button" className={btnGhost} onClick={() => run.template_id !== null && onVariant(run.template_id)}>
                  Открыть шаблон
                </button>
              )}
              {!isActive(run) && (
                <button
                  type="button"
                  className={`ml-auto ${dangerOutlineButton}`}
                  disabled={busy}
                  onClick={() => setConfirmRun(true)}
                >
                  Удалить
                </button>
              )}
            </div>
          )}
          {msg && <ErrorText>{msg}</ErrorText>}
        </div>
      </section>,
      { back: () => { setConfirmRun(false); setOpenRun(null); }, title: run.title || "Без названия" },
    );

  if (categoriesOpen) {
    return layout(
      <CategoryManager
        categories={categories}
        products={products}
        onChanged={async () => {
          await reloadCategories();
          await onChanged();
        }}
      />,
      { back: () => setCategoriesOpen(false), title: "Категории витрины" },
    );
  }

  if (!current || !form) {
    return layout(
      <section aria-label="Видео">
        {loadError && <ErrorText className="px-page-gutter pt-4 lg:px-8">{loadError}</ErrorText>}
        <DataTable
          rows={page}
          rowKey={(row) => row.key}
          empty={
            rows.length
              ? "Ничего не найдено."
              : "Видео пока нет. Соберите шаблон в разделе «Шаблоны» и запустите генерацию — она сразу появится здесь."
          }
          onOpen={(row) => (row.kind === "product" ? setSelected(row.product.id) : setOpenRun(row.run.id))}
          openLabel={(row) => `${row.kind === "product" ? "Открыть видео" : "Открыть генерацию"} ${rowTitle(row)}`}
          columns={[
            {
              key: "title",
              label: "Название",
              cell: (row) => (
                <span className="flex items-center gap-3">
                  {row.kind === "product" ? (
                    <img src={row.product.poster_url} alt="" className="h-10 w-7 flex-none rounded-thumb object-cover" />
                  ) : (
                    <span aria-hidden className="h-10 w-7 flex-none rounded-thumb bg-raised" />
                  )}
                  <b className="font-semibold">{rowTitle(row)}</b>
                </span>
              ),
            },
            {
              key: "category",
              label: "Категория",
              cell: (row) =>
                row.kind === "product"
                  ? (categories.find((category) => category.id === row.product.category_id)?.name ?? "Без категории")
                  : "—",
            },
            { key: "status", label: "Статус", cell: (row) => <Status status={row.status} /> },
            {
              key: "model",
              label: "Модель",
              cell: (row) => (
                <span className="break-all">{row.kind === "product" ? row.product.generation.model : row.run.model}</span>
              ),
            },
            {
              key: "cost",
              label: "Расход",
              cell: (row) => {
                const cost = row.kind === "product" ? row.cost : row.run.cost_rub || null;
                return cost ? rub(cost) : "—";
              },
            },
            { key: "price", label: "Цена", cell: (row) => (row.kind === "product" ? `${row.product.price_rub} ₽` : "—") },
            { key: "orders", label: "Заказы", cell: (row) => (row.kind === "product" ? row.product.orders : "—") },
            {
              key: "created",
              label: "Дата и время",
              cell: (row) => moscowDateTime(row.kind === "product" ? row.product.created_at : row.run.created_at),
            },
          ]}
        />
        <Pagination offset={safeOffset} limit={VIDEO_PAGE} total={visible.length} onChange={setOffset} />
      </section>,
      {
        meta: `${visible.length} из ${rows.length}`,
        toolbar: (
          <>
            <input
              type="search"
              aria-label="Поиск по названию"
              placeholder="Поиск по названию"
              className={toolbarInput}
              value={filter.search}
              onChange={(e) => {
                setFilter({ ...filter, search: e.target.value });
                setOffset(0);
              }}
            />
            <Select
              aria-label="Статус"
              className={toolbarSelect}
              value={filter.status}
              options={STATUS_FILTERS}
              onChange={(status) => {
                setFilter({ ...filter, status });
                setOffset(0);
              }}
            />
            <Select
              aria-label="Вид товара"
              className={toolbarSelect}
              value={filter.kind}
              options={[
                { value: "", label: "Все" },
                { value: "video", label: "Видео" },
                { value: "photo", label: "Фото" },
              ]}
              onChange={(kind) => {
                setFilter({ ...filter, kind });
                setOffset(0);
              }}
            />
            <button type="button" className={btnGhost} onClick={() => setCategoriesOpen(true)}>
              Категории
            </button>
            <button type="button" className={btn} onClick={onCreate}>
              Создать
            </button>
          </>
        ),
      },
    );
  }

  return layout(
    <section aria-label={`Видео ${current.title}`} className={pagePad}>
          <div className="grid gap-4">
            <div className="grid gap-4 sm:grid-cols-product">
              <div className="grid w-full max-w-sample content-start gap-2">
                <ResultMedia
                  key={current.id}
                  kind={current.generation.kind}
                  src={current.example_url}
                  poster={current.poster_url}
                  label={current.title}
                  className="aspect-portrait w-full"
                />
                <DownloadLink
                  href={downloadUrl(current.example_url)}
                  label={current.generation.kind === "photo" ? "Скачать фото" : "Скачать видео"}
                />
                <BannerDownload productId={current.id} />
                {current.generation.kind === "photo" && (
                  <CarouselDownload productId={current.id} slug={current.slug} />
                )}
                <CopyProductLink slug={current.slug} />
              </div>
              <div className="grid content-start gap-3 text-sm">
                <p>
                  <Status status={current.is_active ? "active" : "inactive"} />
                </p>
                <dl className="grid grid-cols-2 gap-x-4 gap-y-1">
                  <dt className="text-muted">Модель</dt>
                  <dd className="break-all">{current.generation.model}</dd>
                  <dt className="text-muted">Фото</dt>
                  <dd>{current.generation.image_mode === "references" ? "референс" : "первый кадр"}</dd>
                  <dt className="text-muted">Качество</dt>
                  <dd>{current.generation.resolution || "—"}</dd>
                  {current.generation.kind !== "photo" && (
                    <>
                      <dt className="text-muted">Длина и звук</dt>
                      <dd>
                        {current.duration_s} с · {current.generation.audio ? "со звуком" : "без звука"}
                      </dd>
                    </>
                  )}
                  <dt className="text-muted">Расход на генерацию</dt>
                  <dd>{(() => { const c = productCost(current, runs); return c ? rub(c) : "не сообщён"; })()}</dd>
                  <dt className="text-muted">Сгенерирован</dt>
                  <dd>{moscowDateTime(current.created_at)}</dd>
                  <dt className="text-muted">Адрес</dt>
                  <dd>/s/{current.slug}</dd>
                </dl>
                <details>
                  <summary className="cursor-pointer font-semibold">Промпт и поля (запечатаны)</summary>
                  <p className="mt-2 whitespace-pre-wrap">{current.prompt}</p>
                  <ul className="mt-2 list-disc pl-5">
                    {current.fields.map((f) => (
                      <li key={f.key}>
                        {f.label} · {f.type}
                      </li>
                    ))}
                  </ul>
                  {Object.keys(current.example_inputs).length > 0 && (
                    <p className="mt-2 text-xs text-muted">
                      Пример: {Object.entries(current.example_inputs).map(([k, v]) => `${k}: ${v}`).join(" · ")}
                    </p>
                  )}
                </details>
                <p className="text-xs text-muted">
                  Пример, промпт, рецепт и поля видео не меняются. Другой рецепт — через «Новый вариант»:
                  настройки копируются в новый шаблон, нужна новая удачная генерация.
                </p>
              </div>
            </div>

            <label className={formLabel}>
              Название
              <input
                className={input}
                value={form.title}
                maxLength={120}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
              />
            </label>
            <label className={formLabel}>
              Описание для клиента
              <textarea
                className={`${input} min-h-24 resize-y`}
                value={form.description}
                maxLength={300}
                rows={3}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </label>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className={formLabel}>
                Цена, ₽
                <input
                  className={input}
                  inputMode="numeric"
                  value={form.price_rub || ""}
                  onChange={(e) => setForm({ ...form, price_rub: Number(e.target.value.replace(/\D/g, "")) || 0 })}
                />
                <span className={formNote}>Новая цена действует только для новых заказов.</span>
              </label>
              <label className={formLabel}>
                Порядок в ленте категории
                <input
                  className={input}
                  inputMode="numeric"
                  value={form.sort_order}
                  onChange={(e) => setForm({ ...form, sort_order: Number(e.target.value.replace(/\D/g, "")) || 0 })}
                />
              </label>
            </div>
            <label className={formLabel}>
              Категория
              <Select
                aria-label="Категория"
                className={input}
                value={form.category_id === null ? "" : String(form.category_id)}
                options={[
                  { value: "", label: "Без категории (скрыт на витрине)" },
                  ...categories
                    .filter(
                      (category) =>
                        category.kind === current.generation.kind || category.id === form.category_id,
                    )
                    .map((category) => ({ value: String(category.id), label: category.name })),
                ]}
                onChange={(value) => setForm({ ...form, category_id: value ? Number(value) : null })}
              />
              <span className={formNote}>На сайте товар виден только в категории своей вкладки: видео или фото.</span>
            </label>
            <Switch checked={form.is_active} disabled={busy} onChange={(is_active) => void patch({ is_active })}>
              Показывать на сайте
            </Switch>
            {msg && <ErrorText>{msg}</ErrorText>}
            {saved && !msg && (
              <p className="text-sm text-muted" aria-live="polite">
                Сохранено ✓
              </p>
            )}
            {confirm ? (
              <ConfirmPanel
                title={`Удалить «${current.title}»?`}
                confirmLabel="Удалить насовсем"
                busy={busy}
                onConfirm={() => void remove()}
                onClose={() => setConfirm(false)}
              >
                Видео пропадёт с сайта и из админки насовсем.
                {current.orders
                  ? ` Заказы по нему (${current.orders}) и их ролики останутся у покупателей.`
                  : " Заказов по нему нет."}
              </ConfirmPanel>
            ) : (
              <div className="flex flex-wrap gap-2 border-t border-line pt-4">
                <button
                  type="button"
                  className={btn}
                  disabled={busy || !form.title.trim() || !form.description.trim() || form.price_rub < 1}
                  onClick={() =>
                    void patch({
                      title: form.title,
                      description: form.description,
                      price_rub: form.price_rub,
                      sort_order: form.sort_order,
                      category_id: form.category_id,
                    })
                  }
                >
                  Сохранить
                </button>
                <button type="button" className={btnGhost} disabled={busy} onClick={() => void variant()}>
                  Новый вариант
                </button>
                <button
                  type="button"
                  className={`ml-auto ${dangerOutlineButton}`}
                  disabled={busy}
                  onClick={() => setConfirm(true)}
                >
                  Удалить
                </button>
              </div>
            )}
            <ProductCheck product={current} />
          </div>
    </section>,
    { back: () => setSelected(null), title: current.title },
  );
}
