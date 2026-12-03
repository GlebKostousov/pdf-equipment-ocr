"""
Переиспользуй SQL-операции репозиториев OCR.

Здесь собраны снимки чтения, проверки ревизий, запись общего аудита и постановка команд
в outbox.
"""

from uuid import uuid4

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
)

from ocr_web.contracts import (
    Document,
)
from ocr_web.errors import (
    DocumentNotFoundError,
    DraftExistsError,
    StaleReviewError,
)

from .schema import (
    AuditRow,
    DocumentRow,
    DraftRow,
    OutboxRow,
    PageRow,
)


async def get_pages(session: AsyncSession, document_id: str) -> list[PageRow]:
    """
    Прочитай листы в порядке исходного PDF.

    Args:
        session: сессия вызывающего репозитория.
        document_id: идентификатор документа.

    Returns:
        Строки листов по возрастанию номера.

    """
    return list(
        await session.scalars(
            select(PageRow)
            .where(PageRow.document_id == document_id)
            .order_by(PageRow.number)
        )
    )


async def get_document(
    session: AsyncSession, document_id: str, *, lock: bool = False
) -> DocumentRow:
    """
    Найди документ и при необходимости заблокируй строку для обновления.

    Args:
        session: сессия вызывающего репозитория.
        document_id: идентификатор документа.
        lock: признак блокировки строки до конца транзакции.

    Returns:
        Строка документа.

    Raises:
        OcrError: документ не найден.

    """
    row = await session.get(DocumentRow, document_id, with_for_update=lock)
    if row is None:
        raise DocumentNotFoundError()
    return row


async def document_summary(session: AsyncSession, row: DocumentRow) -> Document:
    """
    Прочитай сводку и счётчики листов.

    Args:
        session: сессия чтения.
        row: строка документа.

    Returns:
        Состояние и доступные действия для кабинета.

    """
    result = await session.execute(
        select(
            func.count(PageRow.number),
            func.count(PageRow.number).filter(PageRow.status == "completed"),
            func.count(PageRow.number).filter(PageRow.checked),
        ).where(PageRow.document_id == row.id)
    )
    total, completed, checked = result.one()
    return as_document(row, total, completed, checked)


async def read_snapshot(session: AsyncSession) -> None:
    """
    Включи согласованный снимок чтения в начале транзакции.

    Args:
        session: сессия, в которой ещё не читали рабочие таблицы.

    """
    await session.execute(
        text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    )


def enqueue(session: AsyncSession, row: DocumentRow) -> None:
    """
    Добавь команду текущего поколения в исходящую очередь.

    Args:
        session: транзакция, которая меняет документ.
        row: строка документа.

    """
    session.add(
        OutboxRow(id=uuid4().hex, document_id=row.id, generation=row.generation)
    )


def record_audit(
    session: AsyncSession,
    row: DocumentRow,
    actor: str,
    action: str,
    page: int | None = None,
) -> None:
    """
    Запиши действие в той же транзакции, что и изменение документа.

    Args:
        session: сессия записи.
        row: документ после изменения.
        actor: роль, выполнившая действие.
        action: имя операции для журнала.
        page: номер листа при операции над листом.

    """
    session.add(
        AuditRow(
            document_id=row.id,
            actor=actor,
            action=action,
            revision=row.revision,
            page=page,
        )
    )


def as_document(row: DocumentRow, total: int, completed: int, checked: int) -> Document:
    """
    Собери сводку из строки и готовых счётчиков.

    Args:
        row: строка документа.
        total: все физические листы.
        completed: успешно распознанные листы.
        checked: подтверждённые листы.

    Returns:
        Сводка документа для API.

    """
    return Document.model_validate(
        {
            "id": row.id,
            "source": row.source,
            "sha256": row.sha256,
            "status": row.status,
            "revision": row.revision,
            "error": row.error,
            "total": total,
            "completed": completed,
            "checked": checked,
        }
    )


def require_revision(row: DocumentRow, revision: int) -> None:
    """
    Проверь, что операция относится к текущей версии данных.

    Args:
        row: строка с актуальной версией.
        revision: версия, которую видел оператор.

    Raises:
        OcrError: переданная версия устарела.

    """
    if row.revision != revision:
        raise StaleReviewError(revision, row.revision)


def ensure_no_draft(row: DraftRow | None) -> None:
    """
    Проверь, что черновик не блокирует подтверждение или повтор.

    Args:
        row: черновик, затронутый операцией.

    Raises:
        OcrError: оператору нужно сохранить или отменить черновик.

    """
    if row is not None:
        raise DraftExistsError(row.page)
