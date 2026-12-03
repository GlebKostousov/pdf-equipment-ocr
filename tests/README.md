# Проверки OCR

Выполняйте команды из корня проекта.

| Профиль | Команда | Что проверяет |
|---|---|---|
| Без базы | `uv run --locked pytest -q -m no_db` | Настройки приложения и изоляция ключа обработчика. |
| С базой | `uv run --locked pytest -q -m db` | HTTP, транзакции PostgreSQL и доставка через JetStream. |
| Системный | `uv run --locked pytest -q -m isolated_db` | Развёртывание схемы Alembic и её ограничения. |
| Статический | `uv run --locked python -m scripts.check_quality` | Ruff, mypy strict и границы импортов. |
| Сервер | `uv run --locked python -m scripts.check_quality --tests` | Статические проверки и три профиля pytest. |
| Кабинет | `uv run --locked python -m scripts.check_quality --frontend` | Prettier, ESLint, типы Svelte и TypeScript, актуальность OpenAPI и Vitest. |

Для проверок кабинета нужны Node.js 24.22.1 и версия pnpm из
`frontend/package.json`. Установите зависимости командой
`pnpm -C frontend install --frozen-lockfile`. Флаги `--tests` и `--frontend`
можно запускать вместе.

Стенд для PostgreSQL и JetStream запускается командой

```sh
docker compose --env-file .env.example -p ocr-ci up -d --wait postgres nats
```

Для профилей с базой задайте `OCR_TEST_DATABASE_URL` и `OCR_TEST_NATS_URL` из
`.env.example`. Сценарий PostgreSQL создаёт отдельную базу со случайным именем и
удаляет её после завершения. JetStream использует отдельное имя потока.
Тестовый адаптер OCR возвращает подготовленные ответы. Ключ внешнего сервиса
для прогонов не нужен.
