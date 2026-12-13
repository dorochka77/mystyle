import type { Metadata } from "next";
import { LegalPage, Req } from "@/features/legal/LegalPage";
import { OPERATOR } from "@/features/legal/legal";
import { YM_ID } from "@/features/analytics/metrika";
import { strongLink } from "@/shared/ui/styles";

export const metadata: Metadata = {
  alternates: { canonical: "/cookies" },
  title: "Политика cookie — MyFace Style",
};

const COOKIES = [
  ["vg_draft", "держит черновик с загруженным фото, пока заказ не оформлен", "7 дней"],
  ["vg_session", "сессия входа в аккаунт по коду из письма", "30 дней"],
  ["vg_csrf", "защитный токен от подделки запросов", "до 30 дней"],
  ["vg_admin", "вход в панель управления (только для администратора)", "7 дней"],
  ["vg_analytics", "запоминает ответ на плашку cookie (согласие на Метрику или только необходимые)", "1 год"],
  ["vg_ref", "запоминает, по ссылке какого блогера вы пришли на сайт, чтобы учесть покупку для блогера", "30 дней"],
  ["vg_vid", "случайный номер браузера, чтобы владелец видел, сколько людей зашли на сайт, открыли загрузку фото и загрузили фото", "1 год"],
] as const;

export default function CookiesPage() {
  return (
    <LegalPage title="Политика cookie">
      <p>
        Cookie — небольшие файлы, которые сайт сохраняет в браузере. Здесь
        написано, какие cookie ставит сайт MyFace Style (далее — Сайт) и зачем.
      </p>

      <h2>1. Какие cookie мы используем</h2>
      <p>
        Только технические (строго необходимые). Без них не работают вход,
        загрузка фото и защита от подделки запросов. Рекламных cookie на Сайте
        нет.
      </p>
      <ul>
        {COOKIES.map(([name, why, ttl]) => (
          <li key={name}>
            <code>{name}</code> — {why}. Хранится {ttl}.
          </li>
        ))}
      </ul>
      <p>
        Ответ на плашку о cookie Сайт хранит в cookie <code>vg_analytics</code> один
        год, чтобы не показывать её снова в течение этого срока.
      </p>
      {YM_ID ? (
        <p>
          Если вы нажали «Согласен» в плашке, подключается Яндекс Метрика (ООО
          «Яндекс»): она ставит свои cookie и собирает обезличенную статистику
          посещений. Без согласия Метрика не загружается.
        </p>
      ) : (
        <p>Сервисов аналитики на Сайте нет.</p>
      )}

      <h2>2. Как управлять cookie</h2>
      <p>
        Cookie можно удалить или запретить в настройках браузера. Если
        запретить технические cookie, не получится войти в аккаунт и оформить
        заказ.
      </p>

      <h2>3. Контакты</h2>
      <p>
        Вопросы о cookie и персональных данных — на <Req v={OPERATOR.email} />.
        Как мы обрабатываем данные, описано в{" "}
        <a href="/privacy" className={strongLink}>
          политике конфиденциальности
        </a>
        . Реквизиты — на странице{" "}
        <a href="/requisites" className={strongLink}>
          «Реквизиты»
        </a>
        .
      </p>
    </LegalPage>
  );
}
