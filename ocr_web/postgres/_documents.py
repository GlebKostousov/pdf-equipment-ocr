"""
Храни исходные документы и выдавай каталог.

Регистрация резервирует хеш в PostgreSQL, переносит PDF из временного файла и ставит
задание в очередь в рамках одной операции.
"""

from asyncio import CancelledError
from pathlib import Path
from uuid import uuid4

import structlog
from sqlalchemy import func, insert, select, tuple_
from sqlalchemy.ext.asyncio import (
    AsyncSession,
)

from ocr_web.contracts import (
    Document,
)
from ocr_web.errors import (
    InvalidCursorError,
    StorageUnavailableError,
)

from ._records import (
    document_summary,
    enqueue,
    get_document,
    read_snapshot,
    record_audit,
)
from .database import PostgresDatabase
from .schema import (
    DocumentRow,
    PageRow,
)

LOG = structlog.get_logger()


class DocumentRepository:
    """Регистрируй документы и выдавай сводки для кабинета."""

    def __init__(self, database: PostgresDatabase) -> None:
        """
        Подключи доступ к документам.

        Args:
            database: общий пул соединений и корень файлового хранилища.

        """
        self._db = database

    @property
    def root(self) -> Path:
        """
        Верни корень для приёма временных PDF.

        Returns:
            Путь к хранилищу исходников и сканов.

        """
        return self._db.root

    def scan_path(self, document_id: str, number: int) -> Path:
        """
        Построй путь к изображению листа.

        Args:
            document_id: идентификатор документа.
            number: номер физического листа с единицы.

        Returns:
            Путь к JPEG, который создаёт обработчик.

        """
        return self._db.directory(document_id) / f"page-{number}.jpg"

    async def register(
        self,
        staged: Path,
        source: str,
        digest: str,
        pages: int,
        prompt: str,
    ) -> tuple[Document, bool]:
        """
        Зарегистрируй исходник по хешу и поставь задание в очередь.

        Args:
            staged: временный PDF, который можно переместить.
            source: имя исходного файла для кабинета.
            digest: SHA‑256 содержимого.
            pages: число физических листов.
            prompt: инструкция модели для этого документа.

        Returns:
            Сводка и признак создания. При повторном хеше возвращается существующий
            документ.

        Raises:
            OSError: исходник не удалось переместить в хранилище.
            StorageUnavailableError: изменения не удалось зафиксировать в PostgreSQL.

        """
        document_id = uuid4().hex
        folder = self._db.directory(document_id)
        lock_key = int.from_bytes(bytes.fromhex(digest[:16]), signed=True)
        created_folder = False
        try:
            async with self._db.transaction() as session:
                await session.execute(select(func.pg_advisory_xact_lock(lock_key)))
                previous = await session.scalar(
                    select(DocumentRow).where(DocumentRow.sha256 == digest)
                )
                if previous is not None:
                    return await document_summary(session, previous), False
                row = DocumentRow(
                    id=document_id,
                    source=source,
                    sha256=digest,
                    prompt=prompt,
                    status="queued",
                    revision=0,
                    generation=1,
                )
                session.add(row)
                await session.flush()
                await session.execute(
                    insert(PageRow),
                    [{"document_id": row.id, "number": i} for i in range(1, pages + 1)],
                )
                enqueue(session, row)
                record_audit(session, row, "local_operator", "upload")
                await session.flush()
                document = await document_summary(session, row)
                folder.mkdir(parents=True)
                created_folder = True
                staged.replace(folder / "source.pdf")
                return document, True
        except (OSError, StorageUnavailableError, CancelledError):
            await self._discard_unregistered_source(
                folder if created_folder else None, lock_key
            )
            raise

    async def _discard_unregistered_source(
        self, folder: Path | None, lock_key: int
    ) -> None:
        """
        Убери файл после сбоя, если запись о документе отсутствует.

        Args:
            folder: каталог, который успели создать, либо None.
            lock_key: ключ блокировки регистрации по хешу.

        """
        if folder is None:
            return
        try:
            async with self._db.transaction() as session:
                await _remove_source_if_unregistered(session, folder, lock_key)
        except (OSError, StorageUnavailableError) as error:
            LOG.warning(
                "ocr_source_reconcile_required",
                document_id=folder.name,
                error_type=type(error).__name__,
            )

    async def list(self, after: str | None = None, limit: int = 50) -> list[Document]:
        """
        Прочитай страницу каталога от новых документов к старым.

        Args:
            after: идентификатор последнего документа с предыдущей страницы.
            limit: максимум возвращаемых документов.

        Returns:
            Сводки с количеством распознанных и проверенных листов.

        Raises:
            OcrError: курсор указывает на отсутствующий документ.

        """
        async with self._db.session() as session:
            page = select(
                DocumentRow.id,
                DocumentRow.source,
                DocumentRow.sha256,
                DocumentRow.status,
                DocumentRow.revision,
                DocumentRow.error,
                DocumentRow.created_at,
            ).order_by(DocumentRow.created_at.desc(), DocumentRow.id.desc())
            if after is not None:
                cursor = await session.scalar(
                    select(DocumentRow.created_at).where(DocumentRow.id == after)
                )
                if cursor is None:
                    raise InvalidCursorError()
                page = page.where(
                    tuple_(DocumentRow.created_at, DocumentRow.id) < (cursor, after)
                )
            window = page.limit(max(1, min(101, limit))).subquery()
            result = await session.execute(
                select(
                    window,
                    func.count(PageRow.number).label("total"),
                    func.count(PageRow.number)
                    .filter(PageRow.status == "completed")
                    .label("completed"),
                    func.count(PageRow.number).filter(PageRow.checked).label("checked"),
                )
                .join(PageRow, PageRow.document_id == window.c.id)
                .group_by(*window.c)
                .order_by(window.c.created_at.desc(), window.c.id.desc())
            )
            return [Document.model_validate(row) for row in result.mappings()]

    async def get(self, document_id: str) -> Document:
        """
        Прочитай состояние одного документа.

        Args:
            document_id: идентификатор документа.

        Returns:
            Сводка для кабинета.

        Raises:
            OcrError: документ не найден.

        """
        async with self._db.transaction() as session:
            await read_snapshot(session)
            return await document_summary(
                session, await get_document(session, document_id)
            )


async def _remove_source_if_unregistered(
    session: AsyncSession, folder: Path, lock_key: int
) -> None:
    """
    Сверь наличие документа под той же блокировкой перед удалением файла.

    Args:
        session: открытая транзакция сверки.
        folder: каталог с исходным PDF.
        lock_key: ключ блокировки по хешу.

    """
    locked = await session.scalar(select(func.pg_try_advisory_xact_lock(lock_key)))
    if not locked:
        LOG.warning("ocr_source_reconcile_required", document_id=folder.name)
        return
    if await session.get(DocumentRow, folder.name) is not None:
        return
    (folder / "source.pdf").unlink(missing_ok=True)
    folder.rmdir()
