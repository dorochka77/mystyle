"use client";
import { moscowDateTime } from "@/shared/lib/format";
import { ConfirmPanel } from "@/features/admin/ConfirmPanel";
import { ErrorText } from "@/shared/ui/ErrorText";
import { dangerOutlineButton, formLabel, formNote } from "@/shared/ui/styles";
import type { Layout } from "@/features/admin/AdminShell";
import { DataTable, Pagination } from "@/features/admin/DataTable";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  createTemplate,
  createRun,
  publishExample,
  deleteTemplate,
  listTemplates,
  studioState,
  updateTemplate,
  videoModels,
  type Template,
  type TemplateFields,
  type VideoModel,
  type PromptContract,
  type StudioState,
} from "@/features/admin/admin";
import { ContractPreview, PromptPreview } from "@/features/admin/PromptContract";
import { RecipePicker } from "@/features/admin/ModelPicker";
import {
  fieldValue,
  publicFields,
  validField,
  validPhotos,
  type PhotoValues,
} from "@/features/order/product-fields";
import { ProductInputs } from "@/features/order/ProductInputs";
import { btn, btnGhost, input, pagePad } from "@/features/admin/styles";

const PAGE_SIZE = 20;

import { ACTIVE } from "@/features/admin/runs";

function editable(d: Template): TemplateFields {
  const { slug, title, description, prompt, price_rub, sample_inputs } = d;
  const { kind, model, image_mode, resolution, audio } = d.generation;
  return { slug, title, description, prompt, price_rub, sample_inputs, kind, model, image_mode, resolution, audio };
}

/**
 * Шаблоны товаров (в коде — templates). Шаблон — витрина (название, адрес, описание,
 * цена), рецепт, выбранный вручную под задачу (модель из полного каталога, способ передать фото,
 * качество, звук), и промпт под эту модель по контракту переменных. Товар создаётся
 * загрузкой готового примера; генерация через RouterAI остаётся запасным путём.
 */
export function Studio({
  layout,
  openTemplateId = null,
  onProductsChanged,
  onGenerated = () => {},
  onPublished,
}: {
  layout: Layout;
  openTemplateId?: number | null;
  onProductsChanged: () => Promise<void>;
  /** Генерация запущена — показываем её в «Видео» со статусом «Генерация». */
  onGenerated?: () => void;
  /** Товар создан из загруженного примера — открываем его в «Видео». */
  onPublished?: (productId: number) => void;
}) {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<number | null>(openTemplateId);
  const [form, setForm] = useState<TemplateFields | null>(null);
  const [photos, setPhotos] = useState<PhotoValues>({});
  const [state, setState] = useState<StudioState | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [models, setModels] = useState<VideoModel[]>([]);
  const [contract, setContract] = useState<PromptContract | null>(null);
  const [example, setExample] = useState<File | null>(null);
  const [exampleUrl, setExampleUrl] = useState<string | null>(null);
  const attempt = useRef<string | null>(null);
  const pendingInfo = useRef<string | null>(null);
  const finished = useRef<Set<string>>(new Set());

  const current = templates.find((d) => d.id === selected) ?? null;

  const loadTemplates = useCallback(async () => {
    const r = await listTemplates();
    if (!r.ok) return setMsg(r.message);
    setTemplates(r.data);
    return r.data;
  }, []);
  const refresh = useCallback(async () => {
    const r = await studioState();
    if (!r.ok) return setMsg(r.message);
    setState(r.data);
    const done = r.data.runs.filter((x) => !ACTIVE.includes(x.status));
    const fresh = done.filter((x) => !finished.current.has(x.id));
    const first = finished.current.size === 0;
    done.forEach((x) => finished.current.add(x.id));
    // Удачная генерация создаёт видео и удаляет шаблон: обновляем списки.
    if (!first && fresh.some((x) => x.product_id !== null)) {
      await loadTemplates();
      await onProductsChanged();
    }
  }, [loadTemplates, onProductsChanged]);

  useEffect(() => {
    void loadTemplates();
    void refresh();
    void videoModels().then((r) => (r.ok ? setModels(r.data.models) : setMsg(r.message)));
  }, [loadTemplates, refresh]);
  useEffect(() => {
    if (openTemplateId !== null) setSelected(openTemplateId);
  }, [openTemplateId]);
  useEffect(() => {
    if (!example) {
      setExampleUrl(null);
      return;
    }
    const url = URL.createObjectURL(example);
    setExampleUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [example]);
  useEffect(() => {
    if (current) {
      setForm(editable(current));
    } else {
      setForm(null);
      if (selected !== null && templates.length) setSelected(null);
    }
    setPhotos({});
    setExample(null);
    setContract(null);
    setMsg(null);
    setInfo(pendingInfo.current);
    pendingInfo.current = null;
    setSaved(false);
    attempt.current = null;
    // Форма пересобирается только при смене шаблона, не после каждого сохранения.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id]);

  const pending = state?.runs.some((r) => ACTIVE.includes(r.status));
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(() => void refresh(), 5000);
    return () => clearInterval(t);
  }, [pending, refresh]);

  function change(next: TemplateFields) {
    setForm(next);
    setSaved(false);
    setInfo(null);
    attempt.current = null;
  }

  async function add(kind: "video" | "photo" = "video") {
    setBusy(true);
    setMsg(null);
    const r = await createTemplate({ kind });
    setBusy(false);
    if (!r.ok) return setMsg(r.message);
    await loadTemplates();
    setSelected(r.data.id);
  }

  async function save(): Promise<Template | null> {
    if (!current || !form) return null;
    const r = await updateTemplate(current.id, form);
    if (!r.ok) {
      setMsg(r.message);
      return null;
    }
    setTemplates((all) => all.map((d) => (d.id === r.data.id ? r.data : d)));
    return r.data;
  }

  async function saveOnly() {
    setBusy(true);
    setMsg(null);
    setInfo(null);
    const d = await save();
    setBusy(false);
    if (d) setSaved(true);
  }

  async function generate() {
    if (!current || !form || busy) return;
    setBusy(true);
    setMsg(null);
    setInfo(null);
    const d = await save();
    if (!d) return setBusy(false);
    attempt.current ??= crypto.randomUUID();
    const r = await createRun(d.id, photos, attempt.current);
    setBusy(false);
    if (!r.ok) return setMsg(r.message);
    attempt.current = null;
    onGenerated();
  }

  async function publish() {
    if (!current || !form || !example || busy) return;
    setBusy(true);
    setMsg(null);
    setInfo(null);
    const d = await save();
    if (!d) return setBusy(false);
    const r = await publishExample(d.id, example);
    setBusy(false);
    if (!r.ok) return setMsg(r.message);
    await onProductsChanged();
    onPublished?.(r.data.id);
  }

  async function remove() {
    if (!current) return;
    setBusy(true);
    const r = await deleteTemplate(current.id);
    setBusy(false);
    setConfirm(false);
    if (!r.ok) return setMsg(r.message);
    setSelected(null);
    await loadTemplates();
  }

  const runningForCurrent = state?.runs.some(
    (r) => r.template_id === current?.id && ACTIVE.includes(r.status),
  );
  // Поля примера — из живого разбора промта; пока он не пришёл — из сохранённого шаблона.
  const fields = contract
    ? contract.error
      ? []
      : publicFields(contract.fields)
    : publicFields(current?.fields ?? []);
  const photoKind = (form?.kind ?? current?.kind) === "photo";
  const model = models.find((m) => m.id === form?.model && m.kind === (photoKind ? "photo" : "video"));
  const recipeReady = !!model && !!form?.image_mode && (!model.resolutions.length || !!form?.resolution);
  const inputs = form?.sample_inputs ?? {};
  const readyCard =
    !!form &&
    !!form.slug &&
    !!form.title?.trim() &&
    !!form.description?.trim() &&
    !!form.prompt?.trim() &&
    recipeReady &&
    !(contract ? contract.error : current?.contract_error) &&
    !!form.price_rub;
  const generateReady =
    !!readyCard &&
    validPhotos(fields, photos) &&
    fields.every((f) => f.type === "photo" || validField(f, fieldValue(f, inputs)));
  const complete = generateReady;
  const canPublish = !!readyCard && !!example && !runningForCurrent;

  const runningIds = new Set(state?.runs.filter((r) => ACTIVE.includes(r.status)).map((r) => r.template_id));

  const safeOffset = Math.min(
    offset,
    Math.max(0, Math.floor(Math.max(templates.length - 1, 0) / PAGE_SIZE) * PAGE_SIZE),
  );
  const page = templates.slice(safeOffset, safeOffset + PAGE_SIZE);

  if (!current || !form)
    return layout(
      <section aria-label="Шаблоны">
        {msg && <ErrorText className="px-page-gutter pt-4 lg:px-8">{msg}</ErrorText>}
        <DataTable
          rows={page}
          rowKey={(d) => String(d.id)}
          empty="Шаблонов нет. Создайте новый."
          onOpen={(d) => setSelected(d.id)}
          openLabel={(d) => `Открыть шаблон ${d.title || "Без названия"}`}
          columns={[
            { key: "title", label: "Название", cell: (d) => <b className="font-semibold">{d.title || "Без названия"}</b> },
            { key: "price", label: "Цена", cell: (d) => (d.price_rub === null ? "—" : `${d.price_rub} ₽`) },
            { key: "kind", label: "Вид", cell: (d) => (d.kind === "photo" ? "фото" : "видео") },
            { key: "model", label: "Модель", cell: (d) => <span className="break-all">{d.generation.model ?? "—"}</span> },
            { key: "duration", label: "Секунды", cell: (d) => (d.kind === "photo" ? "—" : d.duration_s ?? "—") },
            { key: "contract", label: "Промт", cell: (d) => (d.contract_error ? "ошибка в переменных" : "ок") },
            { key: "updated", label: "Дата и время", cell: (d) => moscowDateTime(d.updated_at) },
            { key: "state", label: "Генерация", cell: (d) => (runningIds.has(d.id) ? "идёт — см. «Видео»" : "—") },
          ]}
        />
        <Pagination offset={safeOffset} limit={PAGE_SIZE} total={templates.length} onChange={setOffset} />
      </section>,
      {
        meta: String(templates.length),
        toolbar: (
          <>
            <button type="button" className={btn} disabled={busy} onClick={() => void add("video")}>
              + Видео
            </button>
            <button type="button" className={btn} disabled={busy} onClick={() => void add("photo")}>
              + Фото
            </button>
          </>
        ),
      },
    );

  return layout(
    <section aria-label={`Шаблон ${current.title || "Без названия"}`} className={pagePad}>
          <div>
            <div className="grid gap-4">
              {info && (
                <p role="status" className="rounded-card bg-card p-3 text-sm">
                  {info}
                </p>
              )}
              <div className="grid gap-4 sm:grid-cols-2">
                <label className={formLabel}>
                  Название
                  <input
                    className={input}
                    value={form.title ?? ""}
                    maxLength={120}
                    onChange={(e) => change({ ...form, title: e.target.value })}
                  />
                </label>
                <label className={formLabel}>
                  Адрес страницы
                  <input
                    className={input}
                    value={form.slug ?? ""}
                    maxLength={64}
                    onChange={(e) => change({ ...form, slug: e.target.value.toLowerCase() })}
                  />
                  <span className={formNote}>/s/{form.slug || "…"} · латиница, цифры, дефис</span>
                </label>
              </div>
              <label className={formLabel}>
                Описание для клиента
                <textarea
                  className={`${input} min-h-24 resize-y`}
                  value={form.description ?? ""}
                  maxLength={300}
                  rows={3}
                  onChange={(e) => change({ ...form, description: e.target.value })}
                />
              </label>
              <label className={formLabel}>
                Промпт для модели
                <textarea
                  className={`${input} min-h-prompt font-normal`}
                  value={form.prompt ?? ""}
                  maxLength={4000}
                  onChange={(e) => change({ ...form, prompt: e.target.value })}
                />
                <span className={formNote}>
                  Промпт пишется под выбранную модель. Клиент промпт и модель не видит; поля клиента и длительность берутся из переменных промпта.
                </span>
              </label>
              <RecipePicker models={models} form={form} onChange={change} disabled={busy} />
              <ContractPreview
                prompt={form.prompt ?? ""}
                recipe={{
                  kind: photoKind ? "photo" : "video",
                  model: form.model ?? "",
                  image_mode: form.image_mode ?? "first_frame",
                  resolution: form.resolution ?? "",
                  audio: form.audio ?? true,
                }}
                onResult={setContract}
              />
              <label className={formLabel}>
                Цена для клиента, ₽
                <input
                  className={input}
                  inputMode="numeric"
                  value={form.price_rub ?? ""}
                  placeholder="обязательно"
                  onChange={(e) => {
                    const v = e.target.value.replace(/\D/g, "");
                    change({ ...form, price_rub: v ? Number(v) : null });
                  }}
                />
                <span className={formNote}>
                  Стоимость генерации зависит от тарифа провайдера. Фактические расходы видны в сводке.
                </span>
              </label>

              <div className="grid gap-3 rounded-card border border-dashed border-ink/40 p-3">
                <p className="text-sm font-semibold">Пример на витрину</p>
                <p className="text-xs text-muted">
                  Загрузите готовое {photoKind ? "фото" : "видео"} — товар создастся без генерации. Рецепт потом проверяете в карточке товара в разделе «Видео», без оплаты через Robokassa.
                </p>
                <label className={formLabel}>
                  Файл примера
                  <input
                    className={input}
                    type="file"
                    accept={photoKind ? "image/jpeg,image/png,image/webp" : "video/mp4,video/webm,video/quicktime"}
                    disabled={busy}
                    onChange={(e) => setExample(e.target.files?.[0] ?? null)}
                  />
                </label>
                {exampleUrl && photoKind && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={exampleUrl} alt="Предпросмотр примера" className="max-h-64 w-auto rounded-card" />
                )}
                {exampleUrl && !photoKind && (
                  <video src={exampleUrl} controls className="max-h-64 w-auto rounded-card" />
                )}
              </div>

              <div className="grid gap-3 rounded-card border border-line p-3">
                <p className="text-sm font-semibold">Генерация через RouterAI</p>
                <p className="text-xs text-muted">
                  Запасной путь: заполните поля как покупатель (лица — синтетические) и нажмите «Сгенерировать». Это списывает деньги провайдера и тоже создаёт товар.
                </p>
                <ProductInputs
                  fields={fields}
                  inputs={inputs}
                  setInputs={(next) => change({ ...form, sample_inputs: next })}
                  photoInputs={photos}
                  setPhotoInputs={(next) => {
                    setPhotos(next);
                    attempt.current = null;
                  }}
                  onBusy={setBusy}
                  disabled={busy}
                />
                <PromptPreview templateId={current.id} onBeforeBuild={save} />
              </div>

              {runningForCurrent && (
                <p role="status" className="text-sm text-muted">
                  По этому шаблону уже идёт генерация — она в разделе «Видео». Следующую можно запустить, когда она закончится.
                </p>
              )}
              {msg && <ErrorText>{msg}</ErrorText>}
              {saved && !msg && !info && (
                <p className="text-sm text-muted" aria-live="polite">
                  Сохранено ✓
                </p>
              )}
              {confirm && current ? (
                <ConfirmPanel
                  title={`Удалить шаблон «${current.title || "Без названия"}»?`}
                  confirmLabel="Удалить"
                  busy={busy}
                  onConfirm={() => void remove()}
                  onClose={() => setConfirm(false)}
                >
                  Шаблон удалится насовсем. Готовые видео это не затронет.
                </ConfirmPanel>
              ) : (
                <div className="flex flex-wrap gap-2 border-t border-line pt-4">
                  <button type="button" className={btnGhost} disabled={busy} onClick={() => void saveOnly()}>
                    Сохранить
                  </button>
                  <button type="button" className={btn} disabled={busy || !canPublish} onClick={() => void publish()}>
                    Создать товар
                  </button>
                  <button type="button" className={btnGhost} disabled={busy || !complete || runningForCurrent} onClick={() => void generate()}>
                    Сгенерировать
                  </button>
                  <button
                    type="button"
                    className={`ml-auto ${dangerOutlineButton}`}
                    disabled={busy || runningForCurrent}
                    onClick={() => setConfirm(true)}
                  >
                    Удалить шаблон
                  </button>
                </div>
              )}
              {!canPublish && (
                <p className="text-xs text-muted">
                  Чтобы создать товар, нужны название, адрес, описание, рецепт (модель, способ передать фото, качество), промпт без ошибок в переменных, цена и файл примера.
                  {!complete ? " Для генерации через RouterAI дополнительно заполните данные примера." : ""}
                </p>
              )}
            </div>
          </div>
    </section>,
    { back: () => setSelected(null), title: current.title || "Без названия" },
  );
}
