# Локальная инфраструктура

Команда из [README](../README.md) поднимает PostgreSQL, JetStream, API и обработчик. Alembic применяет схему, затем `provision` выдаёт отдельные права API, relay и worker. PDF, БД и JetStream хранятся в именованных томах Compose. Обычная команда `down` сохраняет их.

Compose читает `.env` из корня проекта. Ключ `OPENAI_API_KEY` получает только обработчик. Пароли в `.env.example` и `nats.local.conf` предназначены для локального запуска. Для другого окружения задайте собственные пароли, строки подключения, конфигурацию NATS и способ доступа к API.

## Проверки без OpenAI

Для интеграционных тестов запустите PostgreSQL и JetStream и передайте тестовые адреса из `.env.example` в окружение оболочки. Тесты создают отдельные базы и используют подготовленные ответы вместо OpenAI.

```sh
docker compose --env-file .env.example -p ocr-ci up -d --wait postgres nats
uv sync --locked
pnpm -C frontend install --frozen-lockfile
uv run --locked python -m scripts.check_quality --tests --frontend
```

Для интерфейса нужны Node.js и версия pnpm из `frontend/package.json`. [Профили тестов](../tests/README.md).

Если рабочий кабинет уже запущен, используйте его PostgreSQL и JetStream и пропустите запуск `ocr-ci`, чтобы не занять те же порты.

Установите Git-хуки после установки зависимостей.

```sh
uvx --from pre-commit==4.7.0 pre-commit install
```
