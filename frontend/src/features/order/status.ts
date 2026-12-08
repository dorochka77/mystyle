import type { GenerationStatus, OrderStatus, PaymentAttemptStatus, RefundRecordStatus } from "@/shared/api/contract";

// Payment, purchase and execution are separate domains even when a table shows all three.
const PAYMENT: Record<PaymentAttemptStatus, string> = {
  created: "Создан", pending: "Ожидает оплаты", succeeded: "Успешно", canceled: "Отменён", unknown: "Проверяем оплату", needs_review: "Требует проверки",
};
const ORDER: Record<OrderStatus, string> = {
  awaiting_payment: "Ждёт оплаты", paid: "Оплачен", generating: "Делаем разбор", fulfilled: "Готов", failed: "Ошибка создания", needs_review: "Требует проверки", refunding: "Возвращаем деньги", refunded: "Деньги вернули", canceled: "Отменён",
};
const GENERATION: Record<GenerationStatus, string> = {
  queued: "В очереди", submitting: "Отправляется", needs_review: "Требует проверки", submission_unknown: "Отправка требует проверки", running: "Генерируется", succeeded: "Готов", failed: "Сбой",
};
export const paymentStatusLabel = (value: string) => PAYMENT[value as PaymentAttemptStatus] ?? value;
export const orderStatusLabel = (value: string) => ORDER[value as OrderStatus] ?? value;
export const generationStatusLabel = (value: string) => GENERATION[value as GenerationStatus] ?? value;
const RECEIPT: Record<string, string> = {
  pending: "Ожидает", submitting: "Формируется", issued: "Сформирован",
  needs_reconciliation: "Требуется сверка", error: "Ошибка", auth_expired: "Истекла авторизация",
  cancelled: "Аннулирован",
};
const RECEIPT_EMAIL: Record<string, string> = {
  pending: "Ожидает", sent: "Передано SMTP", error: "Ошибка",
};
export const receiptStatusLabel = (value: string) => RECEIPT[value] ?? value;
export const receiptEmailStatusLabel = (value: string) => RECEIPT_EMAIL[value] ?? value;
const REFUND: Record<RefundRecordStatus, string> = {
  requested: "Отправляем в Robokassa", unknown: "Проверяем возврат", pending: "Возврат в обработке", succeeded: "Деньги вернули", canceled: "Возврат отклонён",
};
export const refundStatusLabel = (value: string) => REFUND[value as RefundRecordStatus] ?? value;
