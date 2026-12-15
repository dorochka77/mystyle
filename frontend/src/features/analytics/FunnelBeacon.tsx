"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

import { csrfHeaders } from "@/shared/api/csrf";

const UPLOAD_PATH = "/s/razbor";

async function send(step: "site" | "upload_page") {
  try {
    await fetch("/api/funnel", {
      method: "POST",
      credentials: "same-origin",
      headers: { "content-type": "application/json", ...csrfHeaders() },
      body: JSON.stringify({ step }),
      keepalive: true,
    });
  } catch {
    // Счётчик не должен мешать странице.
  }
}

/** Считает уникальных посетителей для админки. Админку саму не считает. */
export function FunnelBeacon() {
  const path = usePathname();

  useEffect(() => {
    if (!path || path.startsWith("/admin")) return;
    const upload = path === UPLOAD_PATH || path.startsWith(`${UPLOAD_PATH}/`);
    void (async () => {
      await send("site");
      if (upload) await send("upload_page");
    })();
  }, [path]);

  return null;
}
