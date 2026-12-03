/** Общие форматы интерфейса. Деньги приходят с сервера целыми копейками. */
const currency = new Intl.NumberFormat("ru-RU", {
  style: "currency",
  currency: "RUB",
  maximumFractionDigits: 2,
});
const dateTime = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "Europe/Moscow",
});
export const money = (kopecks: number) => currency.format(kopecks / 100);
export const moscowDateTime = (iso: string) =>
  `${dateTime.format(new Date(iso))} МСК`;
