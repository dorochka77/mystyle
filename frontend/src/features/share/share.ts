/** Секретная ссылка на готовый ролик, а не рекламная ссылка на шаблон. */
export type ShareResult = "shared" | "copied" | "cancelled" | "failed";

/** Отправить ссылку (открытку): системное меню «Поделиться», иначе копируем. */
export async function shareLink(
  url: string,
  text: string,
): Promise<ShareResult> {
  try {
    if (navigator.share) {
      await navigator.share({ title: "MyFace Style", text, url });
      return "shared";
    }
    if (navigator.clipboard) {
      await navigator.clipboard.writeText(`${text} ${url}`);
      return "copied";
    }
    return copyText(`${text} ${url}`) ? "copied" : "failed";
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError")
      return "cancelled";
    return copyText(`${text} ${url}`) ? "copied" : "failed";
  }
}

/** Скопировать текст: clipboard, а без HTTPS — по-старому. */
export async function copyToClipboard(s: string): Promise<boolean> {
  try {
    if (navigator.clipboard) {
      await navigator.clipboard.writeText(s);
      return true;
    }
  } catch {
    // ниже — запасной способ
  }
  return copyText(s);
}

// Без HTTPS у браузера нет ни share, ни clipboard: копируем по-старому.
function copyText(s: string): boolean {
  const ta = document.createElement("textarea");
  ta.value = s;
  ta.setAttribute("readonly", "");
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  try {
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    ta.remove();
  }
}
