"""
Опиши таблицы хранилища OCR.

Модели задают ограничения PostgreSQL для репозиториев. Alembic использует общие
метаданные.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Собери общие метаданные моделей PostgreSQL."""


class DocumentRow(Base):
    """
    Храни регистрационные данные и состояние одного PDF.

    Attributes:
        id: Идентификатор каталога и связанных записей.
        source: Имя загруженного файла.
        sha256: Хеш для дедупликации.
        prompt: Инструкция модели на время жизни документа.
        status: Текущий этап обработки.
        generation: Номер команды распознавания.
        revision: Версия операторского результата.
        error: Сообщение о последнем сбое.
        created_at: Время регистрации в базе.

    """

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','processing','failed','review','ready')",
            name="documents_status",
        ),
        CheckConstraint("generation > 0 AND revision >= 0", name="documents_versions"),
        Index("documents_created_idx", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    source: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(Text, unique=True)
    prompt: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    generation: Mapped[int] = mapped_column(server_default=text("1"))
    revision: Mapped[int] = mapped_column(server_default=text("0"))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PageRow(Base):
    """
    Храни рабочее состояние одного физического листа.

    Attributes:
        document_id: Владелец листа.
        number: Номер по порядку PDF с единицы.
        status: Итог распознавания листа.
        checked: Признак подтверждения оператором.
        rejected: Число отброшенных строк.
        items: Текущий список позиций.
        observed_items: Исходные принятые позиции Luna, None при отсутствии снимка.
        cost_usd: Известная стоимость последней попытки в долларах США.

    """

    __tablename__ = "pages"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','completed','error')", name="pages_status"
        ),
        CheckConstraint("number > 0 AND rejected >= 0", name="pages_counts"),
    )

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id"), primary_key=True
    )
    number: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(Text, server_default=text("'pending'"))
    checked: Mapped[bool] = mapped_column(server_default=text("false"))
    rejected: Mapped[int] = mapped_column(server_default=text("0"))
    items: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    observed_items: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB(none_as_null=True)
    )
    cost_usd: Mapped[str | None] = mapped_column(Text)


class PageAttemptRow(Base):
    """
    Храни один исход попытки распознавания листа.

    Attributes:
        document_id: Обрабатываемый PDF.
        number: Физический лист.
        generation: Номер попытки документа.
        status: Результат попытки распознавания.
        cost_usd: Стоимость попытки в долларах США, если известна.
        created_at: Время записи попытки.

    """

    __tablename__ = "page_attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "number"], ["pages.document_id", "pages.number"]
        ),
        CheckConstraint("status IN ('completed','error')", name="page_attempts_status"),
    )

    document_id: Mapped[str] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    generation: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(Text)
    cost_usd: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ExportRow(Base):
    """
    Храни неизменяемую выгрузку подтверждённой ревизии.

    Attributes:
        document_id: Документ с подтверждёнными листами.
        revision: Версия результата оператора.
        payload: Готовое содержимое файла JSON.
        created_at: Время записи выгрузки.

    """

    __tablename__ = "exports"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class OutboxRow(Base):
    """
    Храни команду до подтверждения публикации в JetStream.

    Attributes:
        id: Идентификатор события для дедупликации.
        document_id: Документ в очереди.
        generation: Номер попытки документа.
        created_at: Время постановки команды.
        published_at: Время подтверждённой публикации или None.

    """

    __tablename__ = "ocr_outbox"
    __table_args__ = (
        UniqueConstraint("document_id", "generation"),
        Index(
            "ocr_outbox_pending_idx",
            "created_at",
            "id",
            postgresql_where=text("published_at IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"))
    generation: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditRow(Base):
    """
    Храни запись об изменении документа.

    Attributes:
        id: Порядковый номер события.
        document_id: Изменённый документ.
        actor: Роль, выполнившая операцию.
        action: Машинное имя операции.
        revision: Ревизия, к которой относится событие.
        page: Лист при операции над одним листом.
        at: Время записи события.

    """

    __tablename__ = "review_audit"
    __table_args__ = (Index("review_audit_document_idx", "document_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"))
    actor: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    revision: Mapped[int]
    page: Mapped[int | None]
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class DraftRow(Base):
    """
    Храни последнюю незавершённую форму документа.

    Attributes:
        document_id: Документ с открытой формой.
        page: Лист редактируемой позиции.
        payload: Сохранённые поля, координаты и токен формы.

    """

    __tablename__ = "review_drafts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "page"], ["pages.document_id", "pages.number"]
        ),
    )

    document_id: Mapped[str] = mapped_column(primary_key=True)
    page: Mapped[int]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
