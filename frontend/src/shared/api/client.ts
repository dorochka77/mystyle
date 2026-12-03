/**
 * Типизированный клиент API поверх сгенерированного контракта (schema.d.ts).
 * Путь, метод, параметры пути, тело и ответ берутся из backend/openapi.json:
 * изменение API без `npm run api:types` и правки вызова ломает typecheck.
 */
import type { paths } from "./schema";
import { requestJson, type ApiResult, type Feedback } from "./http";

export type { ApiResult, Feedback };

export type Method = "get" | "post" | "put" | "patch" | "delete";

/** Пути, у которых в контракте есть операция с этим методом. */
export type ApiPath<M extends Method> = {
  [P in keyof paths]: paths[P][M] extends { responses: unknown } ? P : never;
}[keyof paths];

type Op<P extends keyof paths, M extends Method> = Extract<paths[P][M], { responses: unknown }>;
type Json<R> = R extends { content: { "application/json": infer B } } ? B : undefined;
type Success<O> = O extends { responses: infer R }
  ? R extends { 200: infer S }
    ? Json<S>
    : R extends { 201: infer S }
      ? Json<S>
      : undefined
  : never;
type PathParams<O> = O extends { parameters: { path: infer PP } } ? PP : undefined;
type QueryParams<O> = O extends { parameters: { query?: infer Q } }
  ? [Exclude<Q, undefined>] extends [never]
    ? undefined
    : Exclude<Q, undefined>
  : undefined;
type Body<O> = O extends { requestBody: { content: { "application/json": infer B } } } ? B : undefined;

type Args<O> = (PathParams<O> extends undefined ? { path?: undefined } : { path: PathParams<O> }) &
  (Body<O> extends undefined ? { body?: undefined } : { body: Body<O> }) &
  (QueryParams<O> extends undefined ? { query?: undefined } : { query?: QueryParams<O> }) & {
    /** Адрес API для запросов с сервера Next.js; в браузере — тот же origin. */
    base?: string;
    init?: RequestInit;
  };

export type ApiResponse<M extends Method, P extends ApiPath<M>> = Success<Op<P, M>>;

type Loose = {
  path?: Record<string, string | number>;
  query?: Record<string, unknown>;
  body?: unknown;
  base?: string;
  init?: RequestInit;
};

export function buildUrl(path: string, args: Loose): string {
  const url = path.replace(/\{(\w+)\}/g, (_, key: string) => {
    const value = args.path?.[key];
    if (value === undefined) throw new Error(`missing path parameter ${key}`);
    return encodeURIComponent(String(value));
  });
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(args.query ?? {})) {
    if (value !== undefined && value !== null) query.set(key, String(value));
  }
  const qs = query.toString();
  return `${args.base ?? ""}${url}${qs ? `?${qs}` : ""}`;
}

/** Клиент с общими текстами ошибок для своей части интерфейса. */
export function createClient(feedback: Feedback) {
  return function api<M extends Method, P extends ApiPath<M>>(
    method: M,
    path: P,
    ...rest: {} extends Args<Op<P, M>> ? [args?: Args<Op<P, M>>] : [args: Args<Op<P, M>>]
  ): Promise<ApiResult<ApiResponse<M, P>>> {
    const args = (rest[0] ?? {}) as Loose;
    const init: RequestInit = { ...args.init, method: method.toUpperCase() };
    if (args.body !== undefined) {
      init.body = JSON.stringify(args.body);
      init.headers = { ...Object.fromEntries(new Headers(args.init?.headers).entries()), "Content-Type": "application/json" };
    }
    return requestJson<ApiResponse<M, P>>(buildUrl(path, args), init, feedback);
  };
}

/** multipart/form-data на путь из контракта: ответ типизирован, Content-Type с границей ставит браузер. */
export function postForm<P extends ApiPath<"post">>(
  feedback: Feedback,
  path: P,
  form: FormData,
  args?: { path?: Record<string, string | number>; base?: string },
): Promise<ApiResult<ApiResponse<"post", P>>> {
  return requestJson<ApiResponse<"post", P>>(
    buildUrl(path, args ?? {}),
    { method: "POST", body: form, cache: "no-store" },
    feedback,
  );
}
