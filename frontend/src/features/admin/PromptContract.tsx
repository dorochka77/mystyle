"use client";
import { ErrorText } from "@/shared/ui/ErrorText";

import { useEffect, useState } from "react";
import { previewPrompt, promptContract, type ContractRecipe, type PromptContract } from "@/features/admin/admin";
import { btnGhost } from "@/features/admin/styles";

/** Шпаргалка контракта переменных: так пишет промт и человек, и нейросеть. */
export const CONTRACT_HELP = [
  ["{{photo1}}, {{photo2}} …", "фото клиента, номера подряд. Сколько можно — зависит от модели: кадрами (photo1 — первый кадр, photo2 — последний) или референсами («image 1», «image 2»… в промте). Подпись: {{photo1:Ваше фото}}"],
  ["{{photo2?+:Второй человек}}", "флаги фото после номера: «?» — необязательное (в промт ничего не подставляется), «+» — на фото можно несколько людей. photo1 всегда обязательное"],
  ["{{text}}, {{text2}} … {{text5}}", "текст клиента, вставляется как есть. Подпись: {{text:Имя на открытке}}; свой лимит символов (до 60): {{text:Имя:20}}"],
  ["{{choice:Лес|Море}}", "выбор. «Лес=in a snowy forest» — клиент видит «Лес», в промт идёт текст после «=». Подпись: {{choice:Где снимаем?:Лес|Море}}; дальше можно просто {{choice}}"],
  ["{{duration:12}}", "длительность, ровно одна, из тех, что делает выбранная модель; в промт не попадает, уходит параметром"],
] as const;

const TYPE: Record<string, string> = { photo: "фото", text: "текст", choice: "выбор", date: "дата" };

/** Поля клиента и длительность, которые получатся из промта. Обновляется по мере ввода. */
export function ContractPreview({
  prompt,
  recipe,
  onResult,
}: {
  prompt: string;
  /** Рецепт шаблона: от модели и способа передать фото зависят поля и длительность. */
  recipe: ContractRecipe;
  /** Свежий разбор промта — по нему раздел «Шаблоны» строит поля примера. */
  onResult?: (r: PromptContract) => void;
}) {
  const [result, setResult] = useState<PromptContract | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const t = setTimeout(() => {
      void promptContract(prompt, recipe).then((r) => {
        if (!alive) return;
        if (r.ok) {
          setResult(r.data);
          onResult?.(r.data);
          setMsg(null);
        } else setMsg(r.message);
      });
    }, 400);
    return () => {
      alive = false;
      clearTimeout(t);
    };
    // onResult — колбэк родителя; перезапрос нужен только при смене промта или рецепта.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prompt, recipe.kind, recipe.model, recipe.image_mode, recipe.resolution, recipe.audio]);

  return (
    <div className="grid gap-2 rounded-card bg-card p-3 text-sm" aria-label="Поля из промта">
      <p className="font-semibold">Что увидит клиент</p>
      {msg && <ErrorText>{msg}</ErrorText>}
      {result?.error && <ErrorText>Промт не по контракту: {result.error}</ErrorText>}
      {result && !result.error && (
        <>
          {result.fields.length ? (
            <ul className="grid gap-1">
              {result.fields.map((f) => (
                <li key={f.key}>
                  <b className="font-semibold">{f.label}</b>{" "}
                  <span className="text-muted">
                    · {TYPE[f.type] ?? f.type} · {`{{${f.key}}}`}
                    {f.type === "choice" && `: ${f.options.map((o) => o.label).join(", ")}`}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted">Полей нет: ролик только по промту.</p>
          )}
          {recipe.kind !== "photo" && <p className="text-muted">Длительность: {result.duration_s} с</p>}
        </>
      )}
      <details className="text-xs text-muted">
        <summary className="cursor-pointer">Переменные промта</summary>
        <ul className="mt-2 grid gap-1">
          {CONTRACT_HELP.map(([name, text]) => (
            <li key={name}>
              <code className="font-semibold text-ink">{name}</code> — {text}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

/** Какой промт уйдёт в генерацию с сохранёнными данными примера. */
export function PromptPreview({
  templateId,
  onBeforeBuild,
}: {
  templateId: number;
  onBeforeBuild: () => Promise<unknown>;
}) {
  const [result, setResult] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function build() {
    setMsg(null);
    if (!(await onBeforeBuild())) return setResult(null);
    const r = await previewPrompt(templateId);
    if (r.ok) setResult(r.data.prompt);
    else {
      setResult(null);
      setMsg(r.message);
    }
  }

  return (
    <div className="grid gap-2">
      <div>
        <button type="button" className={btnGhost} onClick={() => void build()}>
          Собрать промпт
        </button>
      </div>
      {msg && <ErrorText>{msg}</ErrorText>}
      {result && (
        <p className="text-sm whitespace-pre-wrap" aria-label="Собранный промпт">
          {result}
        </p>
      )}
    </div>
  );
}
