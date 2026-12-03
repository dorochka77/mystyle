"use client";
import type { TemplateFields, PriceRow, VideoModel } from "@/features/admin/admin";
import { formLabel, formNote } from "@/shared/ui/styles";
import { input } from "@/features/admin/styles";

type Mode = "first_frame" | "references";
const yesNo = (v: boolean | null | undefined) => (v == null ? "не сообщает" : v ? "да" : "нет");
const num = (v: number) => v.toLocaleString("ru-RU", { maximumFractionDigits: 4 });

const UNIT: Record<string, string> = {
  second: "за секунду",
  token: "за токен",
  image: "за картинку",
  megapixel: "за мегапиксель",
  megapixel_second: "за мегапиксель-секунду",
  request: "за запрос",
};

/** Строка прайса как её публикует провайдер: цена, единица, вариант и качество. */
export function priceLine(r: PriceRow): string {
  const extra = [r.resolution, r.variant].filter(Boolean).join(", ");
  return `${num(r.price)} ₽ ${UNIT[r.unit] ?? r.unit}${extra ? ` (${extra})` : ""}`;
}

/** Способы передать фото покупателя, которые модель умеет. */
export function modes(m: VideoModel): Mode[] {
  if (m.kind === "photo") return m.supports_references ? ["references"] : [];
  const out: Mode[] = [];
  if (m.frame_types.includes("first_frame")) out.push("first_frame");
  if (m.supports_references) out.push("references");
  return out;
}

export function photoLimit(m: VideoModel, mode: Mode): number {
  if (mode === "first_frame") return m.frame_types.includes("last_frame") ? 2 : 1;
  return Math.min(m.max_image_references ?? 1, 10);
}

/** Всё, что модель принимает и делает, — строками, из каталога RouterAI. */
export function modelFacts(m: VideoModel): [string, string][] {
  const facts: [string, string][] = [
    ["Качество", m.resolutions.join(", ") || "размер не выбирается"],
    ["Пропорции", m.aspect_ratios.join(", ")],
    ["Фото кадром", m.frame_types.includes("last_frame") ? "первый и последний" : m.frame_types.length ? "первый" : "нет"],
    ["Фото референсом", m.supports_references ? `да, до ${m.max_image_references ?? "?"}` : "нет"],
  ];
  if (m.kind === "video")
    facts.push(
      ["Длительность", `${m.durations.join(", ")} с`],
      ["Кадры и референсы вместе", m.frames_exclusive_with_references ? "нет" : "да"],
      ["Видео на вход", yesNo(m.supports_video_input)],
      ["Звук", m.generates_audio ? (m.silenceable ? "есть, выключается" : "есть, не выключается") : yesNo(m.generates_audio)],
    );
  return facts;
}

const MODE_LABEL: Record<Mode, string> = {
  first_frame: "Фото — первый кадр (анимируем этот снимок)",
  references: "Фото — референс (модель строит новый кадр с этим человеком)",
};

/**
 * Рецепт шаблона: модель из полного каталога и её настройки. Всё выбирается вручную под
 * задачу товара; ничего не подставляется само.
 */
export function RecipePicker({
  models,
  form,
  onChange,
  disabled,
}: {
  models: VideoModel[];
  form: TemplateFields;
  onChange: (next: TemplateFields) => void;
  disabled?: boolean;
}) {
  const kind = form.kind ?? "video";
  const list = models.filter((m) => m.kind === kind);
  const model = list.find((m) => m.id === form.model);
  const available = model ? modes(model) : [];
  return (
    <fieldset className="grid gap-3 rounded-card border border-line p-3" disabled={disabled}>
      <legend className="px-1 text-sm font-semibold">Рецепт генерации</legend>
      <label className={formLabel}>
        Модель
        <select
          className={input}
          value={model ? model.id : ""}
          onChange={(e) => onChange({ ...form, model: e.target.value || null, image_mode: null, resolution: null, audio: true })}
        >
          <option value="">— выберите под задачу —</option>
          {list.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name} · {m.id}
            </option>
          ))}
        </select>
        {form.model && !model && <span className="text-sm text-danger">Модели «{form.model}» сейчас нет в каталоге.</span>}
      </label>
      {model && (
        <>
          {model.description && <p className={formNote}>{model.description}</p>}
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs">
            {modelFacts(model).map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-muted">{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
            <dt className="text-muted">Прайс</dt>
            <dd>
              {model.price_rows?.length ? (
                <ul>
                  {model.price_rows.map((r, i) => (
                    <li key={i}>{priceLine(r)}</li>
                  ))}
                </ul>
              ) : (
                "провайдер не сообщает"
              )}
            </dd>
          </dl>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className={formLabel}>
              Как передать фото
              <select
                className={input}
                value={form.image_mode ?? ""}
                onChange={(e) => onChange({ ...form, image_mode: (e.target.value || null) as Mode | null })}
              >
                <option value="">— выберите —</option>
                {available.map((m) => (
                  <option key={m} value={m}>
                    {MODE_LABEL[m]} · до {photoLimit(model, m)} фото
                  </option>
                ))}
              </select>
            </label>
            {model.resolutions.length > 0 && (
              <label className={formLabel}>
                Качество
                <select
                  className={input}
                  value={form.resolution ?? ""}
                  onChange={(e) => onChange({ ...form, resolution: e.target.value || null })}
                >
                  <option value="">— выберите —</option>
                  {model.resolutions.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          {kind === "video" && model.silenceable && (
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.audio ?? true}
                onChange={(e) => onChange({ ...form, audio: e.target.checked })}
              />
              Звук в ролике
            </label>
          )}
        </>
      )}
    </fieldset>
  );
}
