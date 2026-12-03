"use client";
import { razborImageUrl, retakeText, STEPS, type Razbor } from "@/features/order/razbor";
import { cx, outlineButton, primaryButton } from "@/shared/ui/styles";

type State = "done" | "now" | "next";

function stateOf(i: number, razbor: Razbor): State {
  const current = STEPS.findIndex((s) => s.id === razbor.step);
  if (razbor.status === "succeeded" || i < current) return "done";
  return i === current ? "now" : "next";
}

/** Экран ожидания: четыре шага, счётчик картинок и готовые картинки по мере появления. */
export function RazborProgress({
  orderId,
  razbor,
  stalled,
  recheck,
}: {
  orderId: string;
  razbor: Razbor;
  stalled: boolean;
  recheck: () => void;
}) {
  if (razbor.status === "failed") {
    return (
      <div className="mt-5" role="alert">
        <h2 className="font-display text-section leading-heading">
          {razbor.retake_reason ? "Нужно другое фото" : "Не получилось сделать разбор"}
        </h2>
        <p className="mt-2 text-sm text-muted">
          {razbor.retake_reason
            ? retakeText(razbor.retake_reason)
            : "Что-то пошло не так на нашей стороне. Мы уже знаем и вернём деньги, если разбор не получится."}
        </p>
        <a href="/s/razbor" className={cx("mt-4 inline-flex", primaryButton)}>
          {razbor.retake_reason ? "Загрузить другое фото" : "Попробовать ещё раз"}
        </a>
      </div>
    );
  }

  return (
    <div className="mt-5">
      <h2 className="font-display text-section leading-heading">Делаем ваш разбор</h2>
      <p className="mt-2 text-sm text-muted">
        Обычно это занимает несколько минут. Страницу можно не закрывать: всё появится здесь.
      </p>
      <ol className="mt-5 space-y-4">
        {STEPS.map((s, i) => {
          const st = stateOf(i, razbor);
          const counter = s.id === "draw" && st !== "next" && razbor.images_total > 0;
          return (
            <li
              key={s.id}
              data-state={st}
              aria-current={st === "now" ? "step" : undefined}
              className={cx("flex items-start gap-3", st === "next" && "opacity-50")}
            >
              <span
                aria-hidden
                className={cx(
                  "mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-pill text-xs font-bold",
                  st === "done" && "bg-accent text-on-accent",
                  st === "now" && "border-4 border-stone border-t-accent animate-spin",
                  st === "next" && "border-control border-line",
                )}
              >
                {st === "done" ? "✓" : ""}
              </span>
              <span className="text-sm">
                <b>{s.title}</b>
                {counter && (
                  <span className="ml-2 text-muted">
                    {razbor.images_done} из {razbor.images_total}
                  </span>
                )}
                {s.note && st === "now" && <span className="block text-muted">{s.note}</span>}
              </span>
            </li>
          );
        })}
      </ol>
      {razbor.image_variants.length > 0 && (
        <ul className="mt-6 grid grid-cols-3 gap-2" aria-label="Готовые картинки">
          {razbor.image_variants.map((v, n) => (
            <li key={v}>
              {/* Картинка отдаётся владельцу заказа через подписанную ссылку. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={razborImageUrl(orderId, v)}
                alt={`Готовая картинка ${n + 1}`}
                className="aspect-portrait w-full rounded-media bg-media object-cover"
              />
            </li>
          ))}
        </ul>
      )}
      {stalled && (
        <div className="mt-5">
          <p className="text-sm text-muted">
            Разбор идёт дольше обычного. Он не потеряется: можно закрыть страницу и вернуться позже.
          </p>
          <button type="button" onClick={recheck} className={cx("mt-3", outlineButton)}>
            Проверить ещё раз
          </button>
        </div>
      )}
    </div>
  );
}
