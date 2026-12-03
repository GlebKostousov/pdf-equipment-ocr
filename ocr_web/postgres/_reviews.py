"""
Храни результаты операторской проверки, черновики и версии выгрузок.

Обновления проверяют текущую ревизию. Подтверждение последнего листа сохраняет JSON и
журнал действия одной транзакцией.
"""

import json
from uuid import uuid4

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
)

from ocr_web.contracts import (
    AuditEntry,
    BulkReviewPreview,
    Document,
    FormDraft,
    Item,
    Page,
    PageReview,
    make_export,
)
from ocr_web.errors import (
    ExportMissingError,
    ExportUnavailableError,
    PageNotFoundError,
    ReviewScanMissingError,
    ReviewUnavailableError,
    StaleDraftError,
)

from ._records import (
    as_document,
    document_summary,
    ensure_no_draft,
    get_document,
    get_pages,
    read_snapshot,
    record_audit,
    require_revision,
)
from .database import PostgresDatabase
from .schema import (
    AuditRow,
    DocumentRow,
    DraftRow,
    ExportRow,
    PageRow,
)

LOG = structlog.get_logger()

from ocr_web.review import review_page_items


class ReviewRepository:
    """Сохраняй правки и выпускай JSON из подтверждённых листов."""

    def __init__(self, database: PostgresDatabase) -> None:
        """
        Подключи хранилище операторской проверки.

        Args:
            database: пул PostgreSQL и путь к сканам.

        """
        self._db = database

    async def review_snapshot(
        self, document_id: str
    ) -> tuple[Document, list[Page], FormDraft | None]:
        """
        Прочитай документ, листы и черновик одним снимком.

        Args:
            document_id: идентификатор документа.

        Returns:
            Сводка, листы по порядку и черновик, если сохранён.

        Raises:
            OcrError: документ не найден.

        """
        async with self._db.transaction() as session:
            await read_snapshot(session)
            row = await get_document(session, document_id)
            document = await document_summary(session, row)
            pages = [_as_page(page) for page in await get_pages(session, document_id)]
            draft = await session.get(DraftRow, document_id)
            return document, pages, _as_draft(draft, row.revision)

    async def save_review(
        self, document_id: str, number: int, change: PageReview
    ) -> Document:
        """
        Сохрани позиции или подтверди уже сохранённое состояние листа.

        Args:
            document_id: идентификатор документа.
            number: номер листа.
            change: позиции, отметка проверки, ревизия и токен черновика.

        Returns:
            Сводка после операции.

        Raises:
            OcrError: операция недоступна на этой версии, лист или скан отсутствует
                либо позиции и черновик не прошли проверку.

        """
        async with self._db.transaction() as session:
            row = await self._reviewable(session, document_id, change.revision)
            pages = await get_pages(session, document_id)
            page = _review_page(pages, number)
            draft = await session.get(DraftRow, document_id)
            page_draft = draft if draft is not None and draft.page == number else None
            self._validate_page_review(document_id, page_draft, change, number)
            previous = [Item.model_validate(item) for item in page.items]
            observed = [Item.model_validate(item) for item in page.observed_items or []]
            other_ids = {
                item["id"]
                for candidate in pages
                if candidate.number != number
                for item in candidate.items
            }
            items, checked = review_page_items(
                number, change, previous, observed, other_ids
            )
            if checked and all(
                candidate.checked for candidate in pages if candidate is not page
            ):
                ensure_no_draft(draft)
            unchanged = items == previous and checked == page.checked
            await self._consume_page_draft(session, row, page_draft, number, unchanged)
            if unchanged:
                return await document_summary(session, row)
            page.items = [item.model_dump(mode="json") for item in items]
            page.checked = checked
            return self._publish_review(session, row, pages, "save_review", number)

    def _validate_page_review(
        self,
        document_id: str,
        page_draft: DraftRow | None,
        change: PageReview,
        number: int,
    ) -> None:
        """
        Примени отдельные условия для записи правок и подтверждения листа.

        Args:
            document_id: идентификатор документа.
            page_draft: черновик этого листа, если сохранён.
            change: данные команды сохранения.
            number: номер листа.

        Raises:
            OcrError: скан недоступен, есть черновик при подтверждении или его токен
                устарел.

        """
        if change.checked:
            ensure_no_draft(page_draft)
            self._ensure_scan(document_id, number)
        else:
            _require_draft_token(page_draft, change.draft_token)

    async def _consume_page_draft(
        self,
        session: AsyncSession,
        row: DocumentRow,
        draft: DraftRow | None,
        number: int,
        unchanged: bool,
    ) -> None:
        """
        Удали использованный черновик и учти завершение формы в аудите.

        Args:
            session: транзакция сохранения.
            row: документ.
            draft: черновик текущего листа.
            number: номер листа.
            unchanged: признак сохранения без изменений списка или отметки.

        """
        if draft is None:
            return
        await session.delete(draft)
        if unchanged:
            record_audit(session, row, "local_operator", "save_review", number)

    async def verify_preview(self, document_id: str) -> BulkReviewPreview:
        """
        Собери список оставшихся листов перед массовым подтверждением.

        Args:
            document_id: идентификатор документа.

        Returns:
            Номера листов, отдельно недоступные сканы и ревизия предпросмотра.

        Raises:
            OcrError: документ отсутствует, проверка недоступна или есть черновик.

        """
        async with self._db.transaction() as session:
            await read_snapshot(session)
            row = await self._reviewable(session, document_id, lock=False)
            ensure_no_draft(await session.get(DraftRow, document_id))
            numbers = [
                page.number
                for page in await get_pages(session, document_id)
                if not page.checked
            ]
            return BulkReviewPreview(
                revision=row.revision,
                pages=numbers,
                unavailable_pages=[
                    number
                    for number in numbers
                    if not self._has_scan(document_id, number)
                ],
            )

    async def verify_remaining(self, document_id: str, revision: int) -> Document:
        """
        Подтверди оставшиеся листы и сохрани версию JSON.

        Args:
            document_id: идентификатор документа.
            revision: ревизия предпросмотра.

        Returns:
            Сводка после подтверждения.

        Raises:
            OcrError: проверка недоступна, версия устарела, остался черновик или
                отсутствует скан.

        """
        async with self._db.transaction() as session:
            row = await self._reviewable(session, document_id, revision)
            ensure_no_draft(await session.get(DraftRow, document_id))
            pages = await get_pages(session, document_id)
            remaining = [page for page in pages if not page.checked]
            if not remaining:
                return await document_summary(session, row)
            for page in remaining:
                self._ensure_scan(document_id, page.number)
                page.checked = True
            return self._publish_review(session, row, pages, "verify_remaining")

    async def export(self, document_id: str) -> str:
        """
        Верни утверждённый JSON актуальной ревизии.

        Args:
            document_id: идентификатор документа.

        Returns:
            Сериализованный снимок оборудования.

        Raises:
            OcrError: документ не найден или проверка ещё не завершена.
            ExportMissingError: в готовом документе отсутствует снимок ревизии.

        """
        async with self._db.transaction() as session:
            await read_snapshot(session)
            row = await get_document(session, document_id)
            if row.status != "ready":
                raise ExportUnavailableError()
            export = await session.get(ExportRow, (document_id, row.revision))
            if export is None:
                raise ExportMissingError()
            return export.payload

    async def audit(self, document_id: str) -> list[AuditEntry]:
        """
        Прочитай последние 100 действий в хронологическом порядке.

        Args:
            document_id: идентификатор документа.

        Returns:
            Записи журнала от старых к новым.

        Raises:
            OcrError: документ не найден.

        """
        async with self._db.session() as session:
            await get_document(session, document_id)
            rows = await session.scalars(
                select(AuditRow)
                .where(AuditRow.document_id == document_id)
                .order_by(AuditRow.id.desc())
                .limit(100)
            )
            return [
                AuditEntry(
                    actor=row.actor,
                    action=row.action,
                    revision=row.revision,
                    page=row.page,
                    at=row.at,
                )
                for row in reversed(rows.all())
            ]

    async def save_draft(self, document_id: str, draft: FormDraft) -> FormDraft:
        """
        Сохрани поля формы с новым токеном черновика.

        Args:
            document_id: идентификатор документа.
            draft: значения формы с исходной ревизией и прежним токеном.

        Returns:
            Черновик с новым токеном.

        Raises:
            OcrError: документ или лист отсутствует, проверка недоступна, ревизия
                либо токен устарели.

        """
        async with self._db.transaction() as session:
            row = await self._reviewable(session, document_id, draft.revision)
            page = await session.get(PageRow, (document_id, draft.page))
            if page is None:
                raise PageNotFoundError()
            previous = await session.get(DraftRow, document_id)
            _require_draft_token(previous, draft.draft_token)
            saved = draft.model_copy(update={"draft_token": uuid4().hex})
            payload = saved.model_dump(mode="json")
            if previous is None:
                session.add(
                    DraftRow(document_id=document_id, page=draft.page, payload=payload)
                )
            else:
                previous.page = draft.page
                previous.payload = payload
            record_audit(session, row, "local_operator", "save_draft", draft.page)
            return saved

    async def clear_draft(
        self, document_id: str, revision: int, draft_token: str | None = None
    ) -> None:
        """
        Удали только черновик той версии, которую видел оператор.

        Args:
            document_id: идентификатор документа.
            revision: ревизия рабочего документа.
            draft_token: токен удаляемого черновика.

        Raises:
            OcrError: документ отсутствует, проверка недоступна, ревизия или токен
                устарели.

        """
        async with self._db.transaction() as session:
            row = await self._reviewable(session, document_id, revision)
            draft = await session.get(DraftRow, document_id)
            _require_draft_token(draft, draft_token)
            if draft is not None:
                await session.delete(draft)
                record_audit(session, row, "local_operator", "clear_draft", draft.page)

    async def _reviewable(
        self,
        session: AsyncSession,
        document_id: str,
        revision: int | None = None,
        *,
        lock: bool = True,
    ) -> DocumentRow:
        """
        Загрузи документ, доступный оператору для проверки.

        Args:
            session: сессия текущей операции.
            document_id: идентификатор документа.
            revision: ожидаемая ревизия, если нужна проверка.
            lock: признак блокировки строки на время изменения.

        Returns:
            Строка документа в состоянии review или ready.

        Raises:
            OcrError: документ отсутствует, проверка недоступна или версия устарела.

        """
        row = await get_document(session, document_id, lock=lock)
        if row.status not in ("review", "ready"):
            raise ReviewUnavailableError()
        if revision is not None:
            require_revision(row, revision)
        return row

    def _publish_review(
        self,
        session: AsyncSession,
        row: DocumentRow,
        pages: list[PageRow],
        action: str,
        page: int | None = None,
    ) -> Document:
        """
        Увеличь ревизию и зафиксируй итог проверки.

        Args:
            session: транзакция записи.
            row: изменяемый документ.
            pages: рабочие листы документа.
            action: имя действия для аудита.
            page: номер листа при поштучной проверке.

        Returns:
            Сводка новой ревизии. Готовая ревизия получает сохранённый JSON.

        """
        row.revision += 1
        row.status = "ready" if all(item.checked for item in pages) else "review"
        document = as_document(
            row,
            len(pages),
            sum(item.status == "completed" for item in pages),
            sum(item.checked for item in pages),
        )
        if row.status == "ready":
            payload = make_export(
                document.model_dump(),
                row.revision,
                document.total,
                [
                    Item.model_validate(item)
                    for page_row in pages
                    for item in page_row.items
                ],
            )
            session.add(
                ExportRow(
                    document_id=row.id,
                    revision=row.revision,
                    payload=json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                )
            )
        record_audit(session, row, "local_operator", action, page)
        return document

    def _has_scan(self, document_id: str, number: int) -> bool:
        """
        Проверь наличие JPEG на диске.

        Args:
            document_id: идентификатор документа.
            number: номер физического листа.

        Returns:
            Признак доступности скана.

        """
        return (self._db.directory(document_id) / f"page-{number}.jpg").is_file()

    def _ensure_scan(self, document_id: str, number: int) -> None:
        """
        Останови подтверждение листа без доступного скана.

        Args:
            document_id: идентификатор документа.
            number: номер листа.

        Raises:
            OcrError: изображение листа отсутствует.

        """
        if not self._has_scan(document_id, number):
            raise ReviewScanMissingError(number)


def _review_page(pages: list[PageRow], number: int) -> PageRow:
    """
    Найди физический лист в загруженном списке.

    Args:
        pages: листы документа.
        number: номер листа с единицы.

    Returns:
        Строка нужного листа.

    Raises:
        OcrError: номер отсутствует в списке.

    """
    page = next((candidate for candidate in pages if candidate.number == number), None)
    if page is None:
        raise PageNotFoundError()
    return page


def _as_page(row: PageRow) -> Page:
    """
    Собери представление листа для кабинета.

    Args:
        row: строка хранения листа.

    Returns:
        Рабочие позиции и исходный снимок Luna, если он сохранён.

    """
    return Page.model_validate(
        {
            "page": row.number,
            "status": row.status,
            "checked": row.checked,
            "items": row.items,
            "observed_items": row.observed_items,
            "rejected": row.rejected,
        }
    )


def _as_draft(row: DraftRow | None, revision: int) -> FormDraft | None:
    """
    Восстанови форму на текущей ревизии документа.

    Args:
        row: сохранённая строка черновика или None.
        revision: текущая ревизия всего документа.

    Returns:
        Черновик с ранее выданным токеном либо None.

    """
    if row is None:
        return None
    # Правка другого листа меняет версию документа и оставляет этот черновик применимым.
    return FormDraft.model_validate(
        {**row.payload, "revision": revision, "draft_token": _draft_token(row)}
    )


def _draft_token(row: DraftRow | None) -> str | None:
    """
    Прочитай токен сохранённого черновика.

    Args:
        row: строка черновика или None.

    Returns:
        Токен, если он сохранён.

    """
    if row is None:
        return None
    token = row.payload.get("draft_token")
    return token if isinstance(token, str) else None


def _require_draft_token(row: DraftRow | None, supplied: str | None) -> None:
    """
    Сверь токен команды с сохранённой формой.

    Args:
        row: актуальный черновик.
        supplied: токен, полученный с клиентской командой.

    Raises:
        OcrError: версия черновика изменилась.

    """
    if supplied != _draft_token(row):
        raise StaleDraftError()
