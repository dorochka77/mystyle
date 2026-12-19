# MyFace Style (myfacestyle.ru) — правила работы

Этот файл читают первым. Он задаёт границы работы над проектом MyFace Style. Подробности продукта, техники, юридических текстов и эксплуатации — в папке `docs/`.

## Продукт и репозиторий

- **Репозиторий:** `dorochka77/mystyle`, основная ветка — `main`.
- **Сайт:** https://myfacestyle.ru (прод-сервер: `/opt/stylist`, стек — `infra/compose.stylist.yaml` + `infra/caddy/Caddyfile.stylist`).
- **Основной продукт:** персональный разбор лица и стиля по одной фотографии (форма лица, цветотип, палитра, 8 образов со стрижками и оттенками на лице пользователя, PDF на A4) + бесплатный мини-разбор (текст, палитра и 1 образ с водяным знаком).
- **Оплата и промокоды:** Robokassa, поддерживаются промокоды (например, `?promo=...`) и партнёрские ссылки (`?ref=...`).

## Жёсткие правила

- **Никаких платных вызовов RouterAI / Seedream / LLM** в тестах или при разработке без явного согласия владельца.
- **Секреты:** никогда не печатать, не коммитить и не логировать значения из `.env`, ключи API, пароли и токены.
- **Деплой:** перед пушем в `main` локально прогнать тесты бэкенда и фронтенда и убедиться, что на сервере нет активных заказов/разборов/превью.
- **Приватность:** бесплатные мини-разборы не сохраняют и не сравнивают биометрические векторы лиц (лимиты работают по устройству, IP и дневному бюджету); исходные фото, превью и разборы удаляются по расписанию (см. `/privacy`).

## Команды проверки

```bash
# Backend
cd backend && .venv/bin/pytest --ignore=tests/integration -q
cd backend && .venv/bin/ruff check .

# Frontend
cd frontend && npm run typecheck && npm test && npm run build
```

## CI/CD

Workflow `.github/workflows/deploy-stylist.yml` запускается на пуш в `main` и вручную (`workflow_dispatch`):
1. `test` — прогон `pytest --ignore=tests/integration` и `npm run typecheck && npm test`.
2. `build` — сборка и публикация Docker-образов `mystyle-api` и `mystyle-web` в GHCR (с build-args `NEXT_PUBLIC_YM_ID`, `NEXT_PUBLIC_YANDEX_VERIFICATION`, `NEXT_PUBLIC_GOOGLE_VERIFICATION` из GitHub Repository Variables).
3. `deploy` — доставка `infra/` на сервер и перезапуск стека через `infra/deploy/stylist-pull.sh`.
