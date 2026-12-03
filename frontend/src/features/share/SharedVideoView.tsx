"use client";

import { useCallback, useEffect, useState } from "react";
import { getSharedVideo, sharedVideoUrl, type SharedVideo } from "@/features/order/orders";
import { cx, outlineButton, primaryButton } from "@/shared/ui/styles";
import { ResultMedia, wordsFor } from "@/shared/ui/ResultMedia";
import { VideoExpiry } from "@/features/order/VideoExpiry";
import { ErrorText } from "@/shared/ui/ErrorText";
import { Logo } from "@/shared/ui/Logo";

const POLL_MS = 15000;

/** Страница по ссылке «Поделиться»: только видео, скачать и «Сделать такое же». Без входа. */
export function SharedVideoView({ token }: { token: string }) {
  const [card, setCard] = useState<SharedVideo | null>(null);
  const [missing, setMissing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const r = await getSharedVideo(token);
    if (r.ok) {
      setCard(r.data);
      setError(null);
    } else if (r.code === "not_found") {
      setMissing(true);
    } else {
      setError(r.message);
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (card?.state !== "preparing") return;
    const t = setTimeout(() => void load(), POLL_MS);
    return () => clearTimeout(t);
  }, [card, load]);

  const w = wordsFor(card?.kind);
  const cta = card?.product_slug ? `/s/${card.product_slug}?utm_source=share` : "/?utm_source=share";

  return (
    <div className="mx-auto flex min-h-dvh max-w-purchase flex-col px-page-gutter pt-6 pb-10">
      <a href="/?utm_source=share" className="text-control">
        <Logo />
      </a>

      {missing && (
        <p className="mt-10 text-muted">
          Видео недоступно по этой ссылке: она неполная или владелец закрыл к ней доступ.
        </p>
      )}
      {error && <ErrorText className="mt-10">{error}</ErrorText>}

      {card && (
        <main className="mt-6" aria-live="polite">
          {card.state === "ready" && (
            <>
              <ResultMedia
                kind={card.kind}
                label={`${w("Видео")} «${card.product_title}»`}
                src={sharedVideoUrl(token)}
                autoPlay
                className="aspect-portrait w-full"
              />
              <a
                href={sharedVideoUrl(token, true)}
                download
                className={cx("mt-4 flex w-full items-center justify-center", outlineButton)}
              >
                Скачать
              </a>
              <VideoExpiry expiresAt={card.video_expires_at} />
            </>
          )}
          {card.state === "preparing" && (
            <div className="flex aspect-portrait w-full flex-col items-center justify-center rounded-media bg-media p-8 text-center">
              <span className="size-12 animate-spin rounded-pill border-4 border-stone border-t-accent" aria-hidden />
              <p className="mt-4">
                <b>{w("Видео ещё создаётся.")}</b>
                <br />
                <span className="text-muted">Страница обновится сама.</span>
              </p>
            </div>
          )}
          {card.state === "unavailable" && (
            <p className="text-muted">{w("Видео недоступно. Уточните у того, кто прислал ссылку.")}</p>
          )}
          {card.state === "expired" && (
            <p className="text-muted">{w("Видео больше недоступно: оно хранится 30 дней, этот срок прошёл.")}</p>
          )}
        </main>
      )}

      {(card || missing) && (
        <a href={cta} className={cx("mt-8 flex w-full items-center justify-center", primaryButton)}>
          {w("Сделать такое же видео со своим лицом")}
        </a>
      )}
    </div>
  );
}
