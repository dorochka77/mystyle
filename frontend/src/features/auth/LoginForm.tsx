"use client";

import { useEffect, useState } from "react";
import {
  EMAIL_RE,
  requestCode,
  verifyCode,
  type Me,
} from "@/features/auth/auth";
import { consumerInput, cx, formLabel, primaryButton, strongLink } from "@/shared/ui/styles";
import { ErrorText } from "@/shared/ui/ErrorText";
import { CodeSlots } from "@/features/auth/CodeSlots";

/**
 * Вход по коду из письма: сначала почта, потом 6 цифр.
 * Встраивается в шаг оплаты, чтобы загруженное фото не терялось.
 */
export function LoginForm({ onDone }: { onDone: (me: Me) => void }) {
  const [email, setEmail] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [wait, setWait] = useState(0);
  const [privacy, setPrivacy] = useState(false);
  const [pdConsent, setPdConsent] = useState(false);
  const agreed = privacy && pdConsent;

  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait((w) => w - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);

  async function send(to: string) {
    const clean = to.trim();
    if (!EMAIL_RE.test(clean)) {
      setError("Проверьте адрес почты.");
      return;
    }
    if (!privacy) {
      setError("Отметьте, что принимаете политику конфиденциальности.");
      return;
    }
    if (!pdConsent) {
      setError("Отметьте согласие на обработку персональных данных.");
      return;
    }
    setBusy(true);
    setError(null);
    const res = await requestCode(clean);
    setBusy(false);
    if (!res.ok) {
      setError(res.message);
      return;
    }
    setSentTo(clean);
    setCode("");
    setWait(res.data.resend_after_s);
  }

  async function verify(value: string) {
    if (!sentTo || !/^\d{6}$/.test(value)) return;
    setBusy(true);
    setError(null);
    const res = await verifyCode(sentTo, value);
    setBusy(false);
    if (res.ok) {
      onDone(res.data);
    } else {
      setError(res.message);
      setCode("");
    }
  }

  const primary = cx(
    "mt-3 flex w-full items-center justify-center",
    primaryButton,
  );

  if (!sentTo) {
    return (
      <form
        className="mt-3"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void send(email);
        }}
      >
        <p className="text-sm text-muted">
          Пришлём код на почту. Туда же придёт чек и ссылка на готовый разбор.
        </p>
        <label
          className={cx("mt-3", formLabel)}
          htmlFor="login-email"
        >
          Почта
        </label>
        <input
          id="login-email"
          type="email"
          inputMode="email"
          autoComplete="email"
          placeholder="you@mail.ru"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className={consumerInput}
        />
        <label className="mt-3 flex min-h-11 items-center gap-3 text-sm leading-snug">
          <input
            type="checkbox"
            name="privacy"
            checked={privacy}
            onChange={(e) => setPrivacy(e.target.checked)}
            className="size-6 shrink-0 accent-accent"
          />
          <span>
            Принимаю{" "}
            <a
              href="/privacy"
              target="_blank"
              className={strongLink}
            >
              политику конфиденциальности
            </a>
          </span>
        </label>
        <label className="mt-1 flex min-h-11 items-center gap-3 text-sm leading-snug">
          <input
            type="checkbox"
            name="pd_consent"
            checked={pdConsent}
            onChange={(e) => setPdConsent(e.target.checked)}
            className="size-6 shrink-0 accent-accent"
          />
          <span>
            Даю{" "}
            <a
              href="/consent"
              target="_blank"
              className={strongLink}
            >
              согласие на обработку персональных данных
            </a>
          </span>
        </label>
        {error && <ErrorText className="mt-2">{error}</ErrorText>}
        <button
          type="submit"
          disabled={busy || !email || !agreed}
          className={primary}
        >
          <span>{busy ? "Отправляем…" : "Получить код"}</span>
        </button>
      </form>
    );
  }

  return (
    <form
      className="mt-3"
      onSubmit={(e) => {
        e.preventDefault();
        void verify(code);
      }}
    >
      <p className="text-sm text-muted">
        Код отправили на <b className="text-ink">{sentTo}</b>. Он действует 10
        минут. Если письма нет, загляните в «Спам».
      </p>
      <label className="mt-4 block text-sm font-semibold" htmlFor="login-code">
        Код из письма
      </label>
      <CodeSlots
        id="login-code"
        value={code}
        onChange={(v) => {
          setCode(v);
          if (v.length === 6) void verify(v);
        }}
      />
      {error && <ErrorText className="mt-2">{error}</ErrorText>}
      <button
        type="submit"
        disabled={busy || code.length !== 6}
        className={primary}
      >
        <span>{busy ? "Проверяем…" : "Войти"}</span>
      </button>
      <div className="mt-3 flex justify-between text-sm font-semibold">
        <button
          type="button"
          className="underline underline-offset-4"
          onClick={() => {
            setSentTo(null);
            setError(null);
          }}
        >
          Другая почта
        </button>
        <button
          type="button"
          disabled={busy || wait > 0}
          className="underline underline-offset-4 disabled:text-muted disabled:no-underline"
          onClick={() => void send(sentTo)}
        >
          {wait > 0 ? `Новый код через ${wait} с` : "Прислать код ещё раз"}
        </button>
      </div>
    </form>
  );
}
