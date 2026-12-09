"use client";
import { consumerInput, cx, formLabel, primaryButton } from "@/shared/ui/styles";
import { AuthCard } from "@/shared/ui/AuthCard";
import { ErrorText } from "@/shared/ui/ErrorText";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  adminLogin,
  adminLogout,
  adminMe,
  listProducts,
  type AdminProduct,
} from "@/features/admin/admin";
import { Summary, Users, Payments } from "@/features/admin/Reports";
import { Funnel } from "@/features/admin/Funnel";
import { Generations } from "@/features/admin/Generations";
import { Studio } from "@/features/admin/Studio";
import { AdminShell, type Layout, type Section } from "@/features/admin/AdminShell";
import { Products } from "@/features/admin/Products";

type Access = "loading" | "login" | "closed" | "ok";

/** Админка: сводка, пользователи, история генераций, платежи, видео и шаблоны. */
export function AdminView() {
  const [access, setAccess] = useState<Access>("loading");
  const [exiting, setExiting] = useState(false);
  const [exitError, setExitError] = useState<string | null>(null);

  const check = useCallback(async () => {
    const a = await adminMe();
    if (a.ok) return setAccess("ok");
    setAccess(a.message === "Админка закрыта." ? "closed" : "login");
  }, []);

  useEffect(() => {
    void check();
  }, [check]);

  async function logout() {
    if (exiting) return;
    setExiting(true);
    setExitError(null);
    const result = await adminLogout();
    setExiting(false);
    if (result.ok) setAccess("login");
    else setExitError(result.message);
  }

  if (access === "ok")
    return <Workspace onLogout={() => void logout()} exiting={exiting} exitError={exitError} />;

  if (access === "login") return <AuthCard title="Вход в админку"><AdminLogin onDone={() => void check()} /></AuthCard>;
  return (
    <AuthCard title="Админка">
      <p className="mt-4 text-muted">{access === "closed" ? "Админка закрыта." : "Загружаем…"}</p>
    </AuthCard>
  );
}

function AdminLogin({ onDone }: { onDone: () => void }) {
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const r = await adminLogin(login, password);
    setBusy(false);
    if (r.ok) onDone();
    else setError(r.message);
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="mt-6">
      <label className={formLabel}>
        Логин
        <input
          id="admin-login"
          className={consumerInput}
          autoComplete="username"
          value={login}
          onChange={(e) => setLogin(e.target.value)}
        />
      </label>
      <label className={cx("mt-3", formLabel)}>
        Пароль
        <input
          id="admin-password"
          type="password"
          className={consumerInput}
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      {error && <ErrorText className="mt-3">{error}</ErrorText>}
      <button
        type="submit"
        className={cx(primaryButton, "mt-5 w-full")}
        disabled={busy || !login.trim() || !password}
      >
        Войти
      </button>
    </form>
  );
}


function Workspace({ onLogout, exiting, exitError }: {
  onLogout: () => void; exiting: boolean; exitError: string | null;
}) {
  const [section, setSection] = useState<Section>("funnel");
  const [products, setProducts] = useState<AdminProduct[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [openTemplate, setOpenTemplate] = useState<{ id: number | null; nonce: number }>({ id: null, nonce: 0 });
  const [openProductId, setOpenProductId] = useState<number | null>(null);

  const load = useCallback(async () => {
    const r = await listProducts();
    if (r.ok) setProducts(r.data);
    else setError(r.message);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const moved = useRef(false);
  function select(next: Section) {
    moved.current = true;
    setSection(next);
    if (next === "studio") setOpenTemplate((v) => ({ id: null, nonce: v.nonce + 1 }));
    window.scrollTo?.({ top: 0 });
  }

  const layout: Layout = (content, options) => (
    <AdminShell
      section={section}
      onSelect={select}
      onLogout={onLogout}
      exiting={exiting}
      error={exitError ?? error}
      options={options}
      focusHeading={moved.current}
    >
      {content}
    </AdminShell>
  );

  if (section === "funnel") return <Funnel layout={layout} />;
  if (section === "summary") return <Summary layout={layout} />;
  if (section === "users") return <Users layout={layout} />;
  if (section === "generations") return <Generations layout={layout} />;
  if (section === "payments") return <Payments layout={layout} />;
  if (section === "studio")
    return (
      <Studio
        key={openTemplate.nonce}
        layout={layout}
        openTemplateId={openTemplate.id}
        onProductsChanged={load}
        onGenerated={() => select("products")}
        onPublished={(id) => {
          setOpenProductId(id);
          select("products");
        }}
      />
    );
  return (
    <Products
      layout={layout}
      products={products}
      openProductId={openProductId}
      onChanged={load}
      onCreate={() => {
        setOpenTemplate((v) => ({ id: null, nonce: v.nonce + 1 }));
        setSection("studio");
      }}
      onVariant={(id) => {
        setOpenTemplate((v) => ({ id, nonce: v.nonce + 1 }));
        setSection("studio");
      }}
    />
  );
}
