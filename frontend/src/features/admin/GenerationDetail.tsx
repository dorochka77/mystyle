"use client";
/* eslint-disable @next/next/no-img-element -- входные фото админки, за cookie */
import { useEffect, useState } from "react";
import {
  downloadUrl,
  generationPhotoUrl,
  generationVideoUrl,
  getGeneration,
  type AdminGenerationDetail,
} from "@/features/admin/admin";
import { GenerationPreview, generationAmountLabel, generationBuyerLabel } from "@/features/admin/GenerationCard";
import { DownloadLink } from "@/features/admin/DownloadLink";
import { pagePad } from "@/features/admin/styles";
import { generationStatusLabel, orderStatusLabel } from "@/features/order/status";
import { money, moscowDateTime } from "@/shared/lib/format";
import { ErrorText } from "@/shared/ui/ErrorText";

function costLabel(kopecks: number | null) {
  if (kopecks === null) return "—";
  return kopecks > 0 ? money(kopecks) : "не сообщён";
}

/** Карточка одной генерации: плеер, скачивание, статус и входные фото. Внутренние id не показываем. */
export function GenerationDetail({ orderId }: { orderId: string }) {
  const [data, setData] = useState<AdminGenerationDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let current = true;
    void getGeneration(orderId).then((result) => {
      if (!current) return;
      if (result.ok) setData(result.data);
      else setError(result.message);
    });
    return () => {
      current = false;
    };
  }, [orderId]);

  if (!data) {
    return (
      <div className={pagePad}>
        {error ? <ErrorText>{error}</ErrorText> : <p className="text-muted">Загружаем…</p>}
      </div>
    );
  }

  const downloadLabel = data.kind === "photo" ? "Скачать фото" : "Скачать видео";
  const rows: [string, string][] = [
    ["Дата", moscowDateTime(data.created_at)],
    ["Покупатель", generationBuyerLabel(data.source, data.email)],
    ["Сумма", generationAmountLabel(data.source, data.amount_kopecks)],
    ["Заказ", orderStatusLabel(data.order_status)],
    ["Генерация", data.status ? generationStatusLabel(data.status) : "Генерации нет"],
    ["Расход", costLabel(data.cost_kopecks)],
  ];
  if (data.error) rows.push(["Ошибка", data.error]);

  return (
    <section aria-label={`Генерация ${data.template}`} className={pagePad}>
      <div className="grid gap-6 sm:grid-cols-product">
        <div className="grid w-full max-w-sample content-start gap-2">
          <GenerationPreview
            orderId={orderId}
            kind={data.kind}
            title={data.template}
            ready={data.video_ready}
          />
          {data.video_ready && (
            <DownloadLink href={downloadUrl(generationVideoUrl(orderId))} label={downloadLabel} />
          )}
        </div>
        <div className="min-w-0">
          <h2 className="text-section font-semibold">{data.template}</h2>
          <dl className="mt-4 grid divide-y divide-line border-y border-line text-sm">
            {rows.map(([label, value]) => (
              <div key={label} className="grid gap-1 py-3 sm:grid-cols-4 sm:gap-4">
                <dt className="text-muted">{label}</dt>
                <dd className="break-words sm:col-span-3">{value}</dd>
              </div>
            ))}
          </dl>
          <h3 className="mt-6 font-semibold">Промпт</h3>
          <p className="mt-2 max-h-48 overflow-y-auto whitespace-pre-wrap text-sm">{data.prompt}</p>
        </div>
      </div>
      <div className="mt-8">
        <h3 className="font-semibold">Люди и фото этой генерации</h3>
        {data.photos.length === 0 ? (
          <p className="mt-2 text-sm text-muted">
            Исходных фото нет: их не прикладывали или они уже удалены после генерации.
          </p>
        ) : (
          <ul className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {data.photos.map((photo) => (
              <li key={photo.position}>
                <img
                  src={generationPhotoUrl(orderId, photo.position)}
                  alt={photo.label}
                  className="aspect-portrait w-full rounded-media bg-media object-cover"
                />
                <p className="mt-1 text-sm">{photo.label}</p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
