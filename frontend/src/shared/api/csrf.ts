/** Токен из cookie vg_csrf: сервер сверяет его с заголовком у меняющих запросов после входа. */
export function csrfHeaders(): Record<string, string> {
  if (typeof document === "undefined") return {};
  const m = document.cookie.match(/(?:^|;\s*)vg_csrf=([^;]+)/);
  return m?.[1] ? { "X-CSRF-Token": decodeURIComponent(m[1]) } : {};
}
