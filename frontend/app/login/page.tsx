"use client";

import { LoginForm } from "@/features/auth/LoginForm";
import { nav } from "@/features/order/orders";
import { AuthCard } from "@/shared/ui/AuthCard";

export default function LoginPage() {
  return (
    <AuthCard
      title="Вход"
      footer="Нет аккаунта? Просто введите почту — аккаунт создастся сам. Пароль не нужен."
    >
      <LoginForm onDone={() => nav.go("/account")} />
    </AuthCard>
  );
}
