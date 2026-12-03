"""
Запусти миграции через отдельное подключение PostgreSQL.

Alembic использует метаданные хранилища и адрес из переменных окружения.
"""

import asyncio

from alembic import context
from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

from ocr_web._settings import Settings
from ocr_web.postgres.database import postgres_url
from ocr_web.postgres.schema import Base


def run_migrations(connection: Connection) -> None:
    """
    Примени миграции через открытое подключение Alembic.

    Args:
        connection: синхронное подключение в текущей роли миграций.

    """
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_online(database_url: str) -> None:
    """
    Подключись к базе и выполни миграции.

    Args:
        database_url: адрес PostgreSQL для миграций.

    """
    engine = create_async_engine(
        postgres_url(database_url), poolclass=pool.NullPool, hide_parameters=True
    )
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if (connection := context.config.attributes.get("connection")) is not None:
    run_migrations(connection)
elif context.is_offline_mode():
    context.configure(
        dialect_name="postgresql", literal_binds=True, target_metadata=Base.metadata
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run_online(Settings().database_url))
