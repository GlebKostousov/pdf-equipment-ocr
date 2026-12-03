"""
Храни команды между транзакцией загрузки и публикацией в JetStream.

Relay читает ожидающие записи и сохраняет отметку после подтверждения брокера.
"""

from dataclasses import dataclass

import structlog
from sqlalchemy import func, select, update

from .database import PostgresDatabase
from .schema import (
    OutboxRow,
)

LOG = structlog.get_logger()


@dataclass(frozen=True, slots=True)
class OutboxMessage:
    """
    Передай relay сведения для публикации команды.

    Attributes:
        id: Идентификатор записи и ключ дедупликации в JetStream.
        document_id: Документ для распознавания.
        generation: Номер попытки.

    """

    id: str
    document_id: str
    generation: int


class OutboxRepository:
    """Читай ожидающие команды и отмечай опубликованные."""

    def __init__(self, database: PostgresDatabase) -> None:
        """
        Подключи хранилище очереди.

        Args:
            database: пул соединений роли relay.

        """
        self._db = database

    async def outbox(self, limit: int = 20) -> list[OutboxMessage]:
        """
        Выбери ещё не опубликованные команды по времени записи.

        Args:
            limit: максимальный размер выборки.

        Returns:
            Команды для одной итерации relay.

        """
        async with self._db.session() as session:
            rows = await session.scalars(
                select(OutboxRow)
                .where(OutboxRow.published_at.is_(None))
                .order_by(OutboxRow.created_at, OutboxRow.id)
                .limit(max(1, min(100, limit)))
            )
            return [
                OutboxMessage(row.id, row.document_id, row.generation) for row in rows
            ]

    async def mark_published(self, event_id: str) -> None:
        """
        Запиши время подтверждённой публикации.

        Args:
            event_id: идентификатор записи outbox.

        """
        async with self._db.transaction() as session:
            await session.execute(
                update(OutboxRow)
                .where(OutboxRow.id == event_id, OutboxRow.published_at.is_(None))
                .values(published_at=func.now())
            )
