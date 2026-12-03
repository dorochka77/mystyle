/**
 * Типы ответов API из сгенерированного контракта backend/openapi.json.
 * schema.d.ts не правим руками: `npm run api:types` после изменения бэкенда.
 */
import type { components } from "./schema";

export type Schemas = components["schemas"];
export type OrderStatus = Schemas["OrderStatus"];
export type PaymentAttemptStatus = Schemas["PaymentAttemptStatus"];
export type GenerationStatus = Schemas["GenerationStatus"];
export type RefundRecordStatus = Schemas["RefundRecordStatus"];
export type ShareState = Schemas["ShareState"];
