import { api } from "@/shared/api/public-api";
import type { Schemas } from "@/shared/api/contract";

export type Me = Schemas["MeOut"];

export const getMe = () => api("get", "/api/auth/me", { init: { cache: "no-store" } });

export const requestCode = (email: string) =>
  api("post", "/api/auth/request", { body: { email, privacy: true, pd_consent: true } });

export const verifyCode = (email: string, code: string) =>
  api("post", "/api/auth/verify", { body: { email, code, privacy: true, pd_consent: true } });

export const logout = () => api("post", "/api/auth/logout");

export const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
