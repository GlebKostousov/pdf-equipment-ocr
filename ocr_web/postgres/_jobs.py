"""
Отслеживай попытки распознавания в PostgreSQL.

Воркер сохраняет результаты листов и закрывает задания. Повторы получают новое
поколение, чтобы старое сообщение не записало результаты заново.
"""

from asyncio import Lock
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

import structlog
from sqlalchemy import func, pool, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    create_async_engine,
)

from ocr_web.contracts import (
    Document,
    Item,
)
from ocr_web.errors import (
    PageNotFoundError,
    RereadUnavailableError,
    RetryUnavailableError,
    WorkerAlreadyRunningError,
    WorkerLeaseLostError,
)

from ._records import (
    document_summary,
    enqueue,
    ensure_no_draft,
    get_document,
    get_pages,
    record_audit,
    require_revision,
)
from .database import PostgresDatabase
from .schema import (
    DocumentRow,
    DraftRow,
    PageAttemptRow,
    PageRow,
)

LOG = structlog.get_logger()


INTERRUPTED = "Обработка прервалась. Повторите незавершённые листы."
type LeaseCheck = Callable[[], Awaitable[None]]


class JobRepository:
    """Управляй состоянием заданий и попытками по листам."""

    def __init__(self, database: PostgresDatabase) -> None:
        """
        Подключи хранилище заданий.

        Args:
            database: пул соединений и корень файлового хранилища.

        """
        self._db = database

    def directory(self, document_id: str) -> Path:
        """
        Найди каталог исходника и сканов.

        Args:
            document_id: идентификатор документа.

        Returns:
            Путь для обработки листов.

        """
        return self._db.directory(document_id)

    @asynccontextmanager
    async def worker_lease(self) -> AsyncIterator[LeaseCheck]:
        """
        Удерживай отдельное подключение с блокировкой воркера.

        Yields:
            Проверка того, что сессия всё ещё удерживает блокировку.

        Raises:
            WorkerAlreadyRunningError: другой воркер уже удерживает блокировку для базы.

        """
        engine = create_async_engine(
            self._db.url,
            poolclass=pool.NullPool,
            isolation_level="AUTOCOMMIT",
            hide_parameters=True,
        )
        try:
            async with engine.connect() as connection:
                # Отдельное пространство двух integer-ключей для исключения пересечений с SHA-256.
                locked = await connection.scalar(
                    select(func.pg_try_advisory_lock(1380142927, 1))
                )
                if not locked:
                    raise WorkerAlreadyRunningError()
                backend_pid = await connection.scalar(select(func.pg_backend_pid()))
                check_lock = Lock()

                yield partial(_check_worker_lease, connection, backend_pid, check_lock)
        finally:
            await engine.dispose()

    async def claim(self, document_id: str, generation: int) -> str | None:
        """
        Переведи задание текущего поколения в обработку.

        Единственный воркер обрабатывает команды последовательно. Повтор для
        текущего поколения в состоянии processing отмечает прерванную попытку.

        Args:
            document_id: идентификатор документа.
            generation: поколение из команды JetStream.

        Returns:
            Промпт нового задания либо None, если команда не подлежит исполнению.

        """
        async with self._db.transaction() as session:
            row = await session.get(DocumentRow, document_id, with_for_update=True)
            if row is None or row.generation != generation:
                return None
            if row.status != "queued":
                self._record_redelivery(session, row)
                return None
            row.status = "processing"
            record_audit(session, row, "worker", "processing_started")
            return row.prompt

    def _record_redelivery(self, session: AsyncSession, row: DocumentRow) -> None:
        """
        Отметь прерванную обработку при повторной доставке.

        Args:
            session: транзакция захвата задания.
            row: заблокированная строка документа.

        """
        if row.status == "processing":
            row.status = "failed"
            row.error = INTERRUPTED
            record_audit(session, row, "worker", "processing_interrupted")

    async def unfinished(self, document_id: str) -> list[int]:
        """
        Выбери листы без успешного распознавания.

        Args:
            document_id: идентификатор документа.

        Returns:
            Номера листов по порядку исходника.

        """
        async with self._db.session() as session:
            return list(
                await session.scalars(
                    select(PageRow.number)
                    .where(
                        PageRow.document_id == document_id,
                        PageRow.status != "completed",
                    )
                    .order_by(PageRow.number)
                )
            )

    async def page_result(
        self,
        document_id: str,
        number: int,
        items: list[Item] | None,
        rejected: int = 0,
        cost: str | None = None,
        *,
        generation: int | None = None,
    ) -> None:
        """
        Сохрани попытку листа и обнови находки при успехе.

        Args:
            document_id: идентификатор документа.
            number: номер физического листа.
            items: проверенные позиции, None при сбое.
            rejected: число отброшенных строк.
            cost: стоимость в долларах США, если известна.
            generation: поколение команды для защиты от устаревшей записи.

        Raises:
            OcrError: документ не найден.

        """
        async with self._db.transaction() as session:
            row = await get_document(session, document_id, lock=True)
            if not _is_processing(row, generation):
                return
            await _record_page_attempt(session, row, number, items, rejected, cost)

    async def finish(
        self,
        document_id: str,
        error: str | None = None,
        *,
        generation: int | None = None,
    ) -> None:
        """
        Зафиксируй итог актуальной попытки и открой проверку после успеха.

        Args:
            document_id: идентификатор документа.
            error: причина сбоя, если она известна.
            generation: поколение команды для защиты от устаревшей записи.

        Raises:
            OcrError: документ не найден.

        """
        async with self._db.transaction() as session:
            row = await get_document(session, document_id, lock=True)
            if not _is_processing(row, generation):
                return
            document = await document_summary(session, row)
            if document.completed < document.total and not error:
                error = "Некоторые листы не обработаны. Повторите их распознавание."
            row.status = "failed" if error else "review"
            row.error = error
            record_audit(
                session,
                row,
                "worker",
                "processing_failed" if error else "processing_finished",
            )

    async def retry(self, document_id: str) -> Document:
        """
        Создай новую попытку для незавершённых листов.

        Args:
            document_id: идентификатор документа после сбоя.

        Returns:
            Сводка поставленного в очередь документа.

        Raises:
            OcrError: документ отсутствует или ещё не перешёл в состояние сбоя.

        """
        async with self._db.transaction() as session:
            row = await get_document(session, document_id, lock=True)
            if row.status != "failed":
                raise RetryUnavailableError()
            row.status = "queued"
            row.error = None
            row.generation += 1
            await session.execute(
                update(PageRow)
                .where(PageRow.document_id == document_id, PageRow.status == "error")
                .values(status="pending")
            )
            enqueue(session, row)
            record_audit(session, row, "local_operator", "retry")
            return await document_summary(session, row)

    async def reread_page(
        self, document_id: str, number: int, revision: int
    ) -> Document:
        """
        Поставь в очередь один лист с сохранением прежних позиций до успеха.

        Args:
            document_id: идентификатор документа.
            number: номер повторно распознаваемого листа.
            revision: ревизия, которую видел оператор.

        Returns:
            Сводка поставленного в очередь документа.

        Raises:
            OcrError: лист или документ отсутствует, повтор сейчас недоступен,
                ревизия устарела или остался черновик.

        """
        async with self._db.transaction() as session:
            row = await get_document(session, document_id, lock=True)
            pages = await get_pages(session, document_id)
            if not 1 <= number <= len(pages):
                raise PageNotFoundError()
            page = pages[number - 1]
            unfinished = [entry for entry in pages if entry.status != "completed"]
            if not (
                (row.status in ("review", "ready") and not unfinished)
                or (
                    row.status == "failed"
                    and unfinished == [page]
                    and page.observed_items is not None
                )
            ):
                raise RereadUnavailableError()
            require_revision(row, revision)
            ensure_no_draft(await session.get(DraftRow, document_id))
            page.status = "pending"
            page.checked = False
            row.status = "queued"
            row.error = None
            row.generation += 1
            row.revision += 1
            enqueue(session, row)
            record_audit(session, row, "local_operator", "reread_page", number)
            return await document_summary(session, row)

    async def recover_interrupted(self) -> None:
        """Отметь прерванные задания при запуске воркера."""
        async with self._db.transaction() as session:
            rows = await session.scalars(
                update(DocumentRow)
                .where(DocumentRow.status == "processing")
                .values(status="failed", error=INTERRUPTED)
                .returning(DocumentRow)
            )
            for row in rows:
                record_audit(session, row, "worker", "processing_interrupted")


async def _lease_pid(connection: AsyncConnection) -> int | None:
    """
    Получи идентификатор серверной сессии блокировки.

    Args:
        connection: подключение, удерживающее блокировку.

    Returns:
        Идентификатор серверной сессии, если получен.

    Raises:
        WorkerLeaseLostError: не удалось обратиться к PostgreSQL через исходную сессию.

    """
    try:
        return await connection.scalar(select(func.pg_backend_pid()))
    except SQLAlchemyError as error:
        raise WorkerLeaseLostError("Блокировка обработчика OCR потеряна.") from error


async def _check_worker_lease(
    connection: AsyncConnection, backend_pid: int | None, lock: Lock
) -> None:
    """
    Убедись, что воркер по-прежнему работает через исходное подключение.

    Args:
        connection: подключение блокировки.
        backend_pid: исходный идентификатор серверной сессии.
        lock: локальная блокировка проверок подключения.

    Raises:
        WorkerLeaseLostError: исходная сессия потеряна.

    """
    async with lock:
        if connection.closed or connection.invalidated:
            raise WorkerLeaseLostError("Блокировка обработчика OCR потеряна.")
        if await _lease_pid(connection) != backend_pid:
            raise WorkerLeaseLostError("Сессия обработчика OCR изменилась.")


async def _record_page_attempt(
    session: AsyncSession,
    row: DocumentRow,
    number: int,
    items: list[Item] | None,
    rejected: int,
    cost: str | None,
) -> None:
    """
    Учти результат один раз для пары листа и поколения.

    Args:
        session: транзакция записи.
        row: документ и его текущее поколение.
        number: номер листа.
        items: принятые позиции либо None при сбое.
        rejected: число отклонённых строк.
        cost: известная стоимость в долларах США.

    """
    page = await session.get(PageRow, (row.id, number))
    if page is None or page.status == "completed":
        return
    status = "completed" if items is not None else "error"
    recorded = await session.scalar(
        pg_insert(PageAttemptRow)
        .values(
            document_id=row.id,
            number=number,
            generation=row.generation,
            status=status,
            cost_usd=cost,
        )
        .on_conflict_do_nothing()
        .returning(PageAttemptRow.number)
    )
    if recorded is not None:
        _store_page_result(page, status, items, rejected, cost)


def _store_page_result(
    page: PageRow,
    status: str,
    items: list[Item] | None,
    rejected: int,
    cost: str | None,
) -> None:
    """
    Примени исход распознавания к рабочей строке листа.

    Args:
        page: строка листа.
        status: статус попытки.
        items: позиции при успехе.
        rejected: число отброшенных строк.
        cost: стоимость в долларах США.

    """
    page.status = status
    if items is not None:
        page.items = [item.model_dump(mode="json") for item in items]
        page.observed_items = page.items
        page.rejected = rejected
        page.cost_usd = cost


def _is_processing(row: DocumentRow, generation: int | None) -> bool:
    """
    Проверь, относится ли запись к текущей обработке.

    Args:
        row: строка документа.
        generation: поколение команды или None для проверки только состояния.

    Returns:
        Признак того, что результат ещё можно записать.

    """
    return row.status == "processing" and (
        generation is None or row.generation == generation
    )
