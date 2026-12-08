"use client";

import { useEffect, useRef, useState } from "react";
import {
  createProductCheck,
  listProductChecks,
  type AdminGenerationDetail,
  type AdminProduct,
} from "@/features/admin/admin";
import {
  GenerationPreview,
  generationAmountLabel,
  generationBuyerLabel,
} from "@/features/admin/GenerationCard";
import { ACTIVE } from "@/features/admin/runs";
import { btn } from "@/features/admin/styles";
import { publicFields } from "@/features/order/product-fields";
import { ProductInputs } from "@/features/order/ProductInputs";
import { generationStatusLabel } from "@/features/order/status";
import { moscowDateTime } from "@/shared/lib/format";
import { ErrorText } from "@/shared/ui/ErrorText";

const POLL_MS = 3000;

/** Проверка готового товара теми же полями, что у покупателя, без оплаты через Robokassa. */
export function ProductCheck({ product }: { product: AdminProduct }) {
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [photos, setPhotos] = useState<Record<string, string[]>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [current, setCurrent] = useState<AdminGenerationDetail | null>(null);
  const [history, setHistory] = useState<AdminGenerationDetail[]>([]);
  const attempt = useRef<string | null>(null);

  const fields = publicFields(product.fields);
  const kind = product.generation.kind === "photo" ? "photo" : "video";

  async function loadHistory(keep?: AdminGenerationDetail) {
    const listed = await listProductChecks(product.id);
    if (!listed.ok) return;
    setHistory(listed.data);
    if (keep) {
      const fresh = listed.data.find((row) => row.id === keep.id);
      setCurrent(fresh ?? keep);
    }
  }

  useEffect(() => {
    void loadHistory();
    // При смене товара сбрасываем форму и текущую проверку.
    setInputs({});
    setPhotos({});
    setCurrent(null);
    setMsg(null);
    attempt.current = null;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [product.id]);

  useEffect(() => {
    if (!current || !ACTIVE.includes(current.status ?? "")) return;
    const timer = window.setInterval(() => {
      void loadHistory(current);
    }, POLL_MS);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id, current?.status]);

  async function generate() {
    if (busy) return;
    setBusy(true);
    setMsg(null);
    attempt.current ??= crypto.randomUUID();
    const result = await createProductCheck(product.id, photos, inputs, attempt.current);
    setBusy(false);
    if (!result.ok) return setMsg(result.message);
    attempt.current = null;
    setCurrent(result.data);
    await loadHistory(result.data);
  }

  return (
    <section className="grid gap-3 rounded-card border border-line p-3" aria-label="Сгенерировать как покупатель">
      <p className="text-sm font-semibold">Сгенерировать как покупатель</p>
      <p className="text-xs text-muted">
        Заполните те же поля, что на странице товара, и нажмите «Сгенерировать как покупатель».
        Robokassa не вызывается, чек не выставляется, в выручку проверка не попадает. Саму
        генерацию у модели это не отменяет — без неё не будет настоящего результата, и она
        оплачивается у RouterAI.
      </p>
      <ProductInputs
        fields={fields}
        inputs={inputs}
        setInputs={setInputs}
        photoInputs={photos}
        setPhotoInputs={(next) => {
          setPhotos(next);
          attempt.current = null;
        }}
        onBusy={setBusy}
        disabled={busy}
      />
      {msg && <ErrorText>{msg}</ErrorText>}
      <button type="button" className={btn} disabled={busy} onClick={() => void generate()}>
        Сгенерировать как покупатель
      </button>
      {current && (
        <div className="grid gap-3 sm:grid-cols-generation sm:items-start">
          <GenerationPreview
            orderId={current.id}
            kind={kind}
            title={product.title}
            ready={current.video_ready}
          />
          <div className="min-w-0 text-sm">
            <p>{generationStatusLabel(current.status ?? "")}</p>
            <p className="mt-1 text-muted">
              {moscowDateTime(current.created_at)} · {generationAmountLabel(current.source, current.amount_kopecks)}
            </p>
            <p className="mt-1 text-muted">{generationBuyerLabel(current.source, current.email)}</p>
          </div>
        </div>
      )}
      {history.length > 0 && (
        <ul className="grid gap-1 text-sm">
          {history.map((row) => (
            <li key={row.id}>
              <button
                type="button"
                className={`w-full rounded-card px-2 py-1 text-left ${row.id === current?.id ? "bg-media" : "hover:bg-media"}`}
                onClick={() => setCurrent(row)}
              >
                {moscowDateTime(row.created_at)} · {generationStatusLabel(row.status ?? "")}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
