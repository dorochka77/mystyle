"use client";

import { useEffect, useState } from "react";
import { OrderStatus } from "@/features/order/OrderStatus";
import { api } from "@/shared/api/public-api";
import { ErrorText } from "@/shared/ui/ErrorText";

/** Персональная ссылка из письма: открывает оплаченный разбор без входа. */
export function SharedRazbor({ token }: { token: string }) {
  const [id, setId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    void api("get", "/api/share/{token}/order", {
      path: { token },
      init: { cache: "no-store", credentials: "include" },
    }).then((res) => {
      if (!live) return;
      if (res.ok && res.data) setId(res.data.id);
      else setError("Эта ссылка не открывает разбор. Проверьте её или откройте письмо ещё раз.");
    });
    return () => {
      live = false;
    };
  }, [token]);

  if (error) {
    return (
      <main className="mx-auto max-w-purchase px-page-gutter py-16">
        <ErrorText>{error}</ErrorText>
      </main>
    );
  }
  if (!id) return null;
  return <OrderStatus id={id} />;
}
