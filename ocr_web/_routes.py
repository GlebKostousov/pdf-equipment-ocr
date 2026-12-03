"""
Свяжи HTTP-маршруты с операциями OCR.

Кабинет загружает PDF, опрашивает распознавание, сохраняет правки и скачивает
утверждённую выгрузку.
"""

from pathlib import Path
from typing import Annotated, cast

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from equipment_fields import ATTRIBUTES

from ._pdf import MAX_PAGES
from .contracts import (
    AuditEntry,
    BulkReviewPreview,
    Document,
    EquipmentExport,
    ErrorResponse,
    FormDraft,
    Page,
    PageReview,
    ReviewRevision,
    ReviewSnapshot,
)
from .errors import (
    FrontendMissingError,
    PageNotFoundError,
    ReviewUnavailableError,
    ScanNotFoundError,
)
from .intake import accept_pdf
from .postgres import (
    DocumentRepository,
    JobRepository,
    PostgresDatabase,
    ReviewRepository,
)

NO_STORE = {"Cache-Control": "no-store"}
REVIEW_ERRORS: dict[int | str, dict[str, object]] = {
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
}


class Health(BaseModel):
    """
    Сообщи, что HTTP-роль и PostgreSQL доступны.

    Attributes:
        status: Признак успешной проверки хранилища.

    """

    status: str


async def _database(request: Request) -> PostgresDatabase:
    """
    Возьми доступ к PostgreSQL из контекста приложения.

    Args:
        request: запрос, связанный с приложением.

    Returns:
        Соединения и транзакции HTTP-роли.

    """
    return cast(PostgresDatabase, request.app.state.database)


async def _documents(request: Request) -> DocumentRepository:
    """
    Возьми репозиторий исходных документов.

    Args:
        request: запрос, связанный с приложением.

    Returns:
        Репозиторий для регистрации и чтения документов.

    """
    return cast(DocumentRepository, request.app.state.documents)


async def _jobs(request: Request) -> JobRepository:
    """
    Возьми репозиторий операций над заданиями.

    Args:
        request: запрос, связанный с приложением.

    Returns:
        Репозиторий для повторов распознавания.

    """
    return cast(JobRepository, request.app.state.jobs)


async def _reviews(request: Request) -> ReviewRepository:
    """
    Возьми репозиторий операторской проверки.

    Args:
        request: запрос, связанный с приложением.

    Returns:
        Репозиторий для снимков, правок и выгрузок.

    """
    return cast(ReviewRepository, request.app.state.reviews)


Database = Annotated[PostgresDatabase, Depends(_database)]
Documents = Annotated[DocumentRepository, Depends(_documents)]
Jobs = Annotated[JobRepository, Depends(_jobs)]
Reviews = Annotated[ReviewRepository, Depends(_reviews)]
router = APIRouter()


def _frontend(request: Request) -> FileResponse:
    """
    Отдай HTML кабинета из собранного фронтенда.

    Args:
        request: запрос с настройкой пути к сборке.

    Returns:
        Входной HTML без кеширования.

    Raises:
        OcrError: статическая сборка отсутствует.

    """
    index = cast(Path, request.app.state.frontend_dir) / "index.html"
    if not index.is_file():
        raise FrontendMissingError()
    return FileResponse(index, media_type="text/html", headers=NO_STORE)


@router.get("/", include_in_schema=False)
async def home(request: Request) -> FileResponse:
    """
    Открой каталог документов.\f

    Args:
        request: запрос браузера.

    Returns:
        HTML кабинета.

    Raises:
        OcrError: фронтенд не собран.

    """
    return _frontend(request)


@router.get("/documents/{document_id}/review", include_in_schema=False)
async def review(document_id: str, store: Documents, request: Request) -> FileResponse:
    """
    Открой кабинет проверки существующего документа.\f

    Args:
        document_id: идентификатор документа.
        store: репозиторий исходников.
        request: запрос браузера.

    Returns:
        HTML кабинета.

    Raises:
        OcrError: документ либо сборка кабинета отсутствует.

    """
    await store.get(document_id)
    return _frontend(request)


@router.get("/healthz", response_model=Health, summary="Проверить хранилище")
async def health(store: Database) -> Health:
    """
    Проверь доступность хранилища HTTP-роли.\f

    Args:
        store: соединения PostgreSQL.

    Returns:
        Статус успешной проверки.

    """
    await store.health()
    return Health(status="ok")


@router.post(
    "/api/documents",
    response_model=Document,
    status_code=202,
    summary="Принять PDF на распознавание",
    responses={200: {"model": Document}, 413: {"model": ErrorResponse}},
)
async def create_document(
    file: Annotated[UploadFile, File(json_schema_extra={"format": "binary"})],
    response: Response,
    store: Documents,
) -> Document:
    """
    Прими PDF на распознавание либо верни существующий документ по хешу.\f

    Args:
        file: поле загружаемого PDF.
        response: ответ для выбора HTTP-статуса.
        store: репозиторий регистрации.

    Returns:
        Сводка документа. Статус 202 при создании и 200 при повторной загрузке.

    Raises:
        OcrError: PDF повреждён либо превышает ограничение по размеру или листам.

    """
    document, created = await accept_pdf(
        store.root, file.file, file.filename or "document.pdf", store.register
    )
    response.status_code = 202 if created else 200
    response.headers["Location"] = f"/api/documents/{document.id}"
    return document


@router.get(
    "/api/documents", response_model=list[Document], summary="Найти загруженные PDF"
)
async def list_documents(
    response: Response,
    store: Documents,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Максимум документов за один запрос")
    ] = 50,
    after: Annotated[
        str | None, Query(description="Курсор из заголовка X-Next-Cursor")
    ] = None,
) -> list[Document]:
    """
    Верни страницу каталога документов.\f

    Args:
        response: ответ для заголовка следующего курсора.
        store: репозиторий документов.
        limit: максимум элементов страницы.
        after: идентификатор последнего документа с предыдущей страницы.

    Returns:
        Документы от новых к старым.

    Raises:
        OcrError: курсор указывает на отсутствующий документ.

    """
    response.headers.update(NO_STORE)
    documents = await store.list(limit=limit + 1, after=after)
    if len(documents) > limit:
        response.headers["X-Next-Cursor"] = documents[limit - 1].id
    return documents[:limit]


@router.get(
    "/api/documents/{document_id}",
    response_model=Document,
    summary="Узнать статус документа",
    responses=REVIEW_ERRORS,
)
async def document_status(
    document_id: str, response: Response, store: Documents
) -> Document:
    """
    Верни текущее состояние для опроса кабинетом.\f

    Args:
        document_id: идентификатор документа.
        response: ответ, которому запрещается кеширование.
        store: репозиторий документов.

    Returns:
        Сводка с доступными действиями.

    Raises:
        OcrError: документ не найден.

    """
    response.headers.update(NO_STORE)
    return await store.get(document_id)


@router.get(
    "/api/documents/{document_id}/review",
    response_model=ReviewSnapshot,
    summary="Открыть все листы и сохранённый черновик",
    responses=REVIEW_ERRORS,
)
async def review_snapshot(
    document_id: str, response: Response, store: Reviews
) -> ReviewSnapshot:
    """
    Верни согласованные данные для экрана проверки.\f

    Args:
        document_id: идентификатор документа.
        response: ответ без кеширования.
        store: репозиторий операторской проверки.

    Returns:
        Документ, листы, подписи характеристик и сохранённый черновик.

    Raises:
        OcrError: документ не найден или проверка ещё недоступна.

    """
    response.headers.update(NO_STORE)
    doc, pages, draft = await store.review_snapshot(document_id)
    if "review" not in doc.actions and not any(
        page.status != "completed" and page.observed_items is not None for page in pages
    ):
        raise ReviewUnavailableError()
    return ReviewSnapshot(document=doc, pages=pages, attributes=ATTRIBUTES, draft=draft)


@router.get(
    "/api/documents/{document_id}/pages/{number}",
    response_model=Page,
    summary="Посмотреть позиции и исходное распознавание листа",
    responses=REVIEW_ERRORS,
)
async def page_details(
    document_id: str, number: int, response: Response, store: Reviews
) -> Page:
    """
    Верни рабочие позиции одного листа.\f

    Args:
        document_id: идентификатор документа.
        number: номер физического листа.
        response: ответ без кеширования.
        store: репозиторий операторской проверки.

    Returns:
        Состояние и позиции листа.

    Raises:
        OcrError: документ или лист не найден.

    """
    response.headers.update(NO_STORE)
    doc, pages, _ = await store.review_snapshot(document_id)
    if not 1 <= number <= doc.total:
        raise PageNotFoundError()
    return pages[number - 1]


@router.get(
    "/api/documents/{document_id}/audit",
    response_model=list[AuditEntry],
    summary="Посмотреть журнал изменений",
    responses=REVIEW_ERRORS,
)
async def audit(
    document_id: str, response: Response, store: Reviews
) -> list[AuditEntry]:
    """
    Верни историю изменений документа.\f

    Args:
        document_id: идентификатор документа.
        response: ответ без кеширования.
        store: репозиторий журнала проверки.

    Returns:
        Последние записи аудита по времени.

    Raises:
        OcrError: документ не найден.

    """
    response.headers.update(NO_STORE)
    return await store.audit(document_id)


@router.post(
    "/api/documents/{document_id}/retry",
    response_model=Document,
    status_code=202,
    summary="Повторить незавершённое распознавание",
    responses=REVIEW_ERRORS,
)
async def retry(document_id: str, store: Jobs) -> Document:
    """
    Поставь незавершённые листы в очередь после сбоя.\f

    Args:
        document_id: идентификатор документа.
        store: репозиторий заданий.

    Returns:
        Сводка новой попытки.

    Raises:
        OcrError: документ не найден или повтор сейчас недоступен.

    """
    return await store.retry(document_id)


@router.post(
    "/api/documents/{document_id}/pages/{number}/reread",
    response_model=Document,
    status_code=202,
    summary="Отправить один лист на повторное распознавание",
    responses=REVIEW_ERRORS,
)
async def reread_page(
    document_id: str, number: int, change: ReviewRevision, store: Jobs
) -> Document:
    """
    Поставь один выбранный лист на повторное распознавание.\f

    Args:
        document_id: идентификатор документа.
        number: номер выбранного листа.
        change: ревизия документа из кабинета.
        store: репозиторий заданий.

    Returns:
        Сводка после постановки в очередь.

    Raises:
        OcrError: повтор недоступен, версия устарела, остался черновик или лист
            отсутствует.

    """
    return await store.reread_page(document_id, number, change.revision)


@router.put(
    "/api/documents/{document_id}/draft",
    response_model=FormDraft,
    summary="Сохранить заполненную форму как черновик",
    responses=REVIEW_ERRORS,
)
async def save_draft(document_id: str, draft: FormDraft, store: Reviews) -> FormDraft:
    """
    Сохрани значения незавершённой формы.\f

    Args:
        document_id: идентификатор документа.
        draft: поля формы с ревизией и прежним токеном.
        store: репозиторий операторской проверки.

    Returns:
        Форма с новым токеном.

    Raises:
        OcrError: документ или лист недоступен либо исходная версия формы устарела.

    """
    return await store.save_draft(document_id, draft)


@router.delete(
    "/api/documents/{document_id}/draft",
    status_code=204,
    summary="Отменить редактирование несохранённой формы",
    responses=REVIEW_ERRORS,
)
async def clear_draft(
    document_id: str,
    revision: Annotated[int, Query(ge=0)],
    store: Reviews,
    draft_token: Annotated[str | None, Query(max_length=64)] = None,
) -> Response:
    """
    Удали текущий черновик по его токену.\f

    Args:
        document_id: идентификатор документа.
        revision: ожидаемая ревизия.
        store: репозиторий операторской проверки.
        draft_token: токен формы.

    Returns:
        Ответ 204 без тела.

    Raises:
        OcrError: документ недоступен, ревизия или токен устарели.

    """
    await store.clear_draft(document_id, revision, draft_token)
    return Response(status_code=204)


@router.get("/documents/{document_id}/page-{number}.jpg", include_in_schema=False)
async def scan(document_id: str, number: int, store: Documents) -> FileResponse:
    """
    Отдай исходный JPEG листа для проверки.\f

    Args:
        document_id: идентификатор документа.
        number: номер физического листа.
        store: репозиторий путей сканов.

    Returns:
        JPEG без кеширования.

    Raises:
        OcrError: документ либо скан не найден.

    """
    doc = await store.get(document_id)
    path = store.scan_path(doc.id, number)
    if not 1 <= number <= min(doc.total, MAX_PAGES) or not path.is_file():
        raise ScanNotFoundError()
    return FileResponse(path, media_type="image/jpeg", headers=NO_STORE)


@router.put(
    "/api/documents/{document_id}/pages/{number}/review",
    response_model=Document,
    summary="Сохранить правки или подтвердить лист",
    responses=REVIEW_ERRORS,
)
async def save_review(
    document_id: str, number: int, change: PageReview, store: Reviews
) -> Document:
    """
    Сохрани правки листа или подтверди его сохранённое состояние.\f

    Args:
        document_id: идентификатор документа.
        number: номер листа.
        change: позиции, отметка и версия документа.
        store: репозиторий операторской проверки.

    Returns:
        Сводка документа после сохранения.

    Raises:
        OcrError: версия устарела, лист недоступен или данные проверки отклонены.

    """
    return await store.save_review(document_id, number, change)


@router.get(
    "/api/documents/{document_id}/verify-remaining/preview",
    response_model=BulkReviewPreview,
    summary="Посмотреть оставшиеся листы перед подтверждением",
    responses=REVIEW_ERRORS,
)
async def verify_preview(
    document_id: str, response: Response, store: Reviews
) -> BulkReviewPreview:
    """
    Покажи оставшиеся листы перед массовым подтверждением.\f

    Args:
        document_id: идентификатор документа.
        response: ответ без кеширования.
        store: репозиторий операторской проверки.

    Returns:
        Ревизия, список оставшихся листов и номера недоступных сканов.

    Raises:
        OcrError: проверка недоступна или остался черновик.

    """
    response.headers.update(NO_STORE)
    return await store.verify_preview(document_id)


@router.post(
    "/api/documents/{document_id}/verify-remaining",
    response_model=Document,
    summary="Подтвердить оставшиеся листы и выпустить JSON",
    responses=REVIEW_ERRORS,
)
async def verify_remaining(
    document_id: str, change: ReviewRevision, store: Reviews
) -> Document:
    """
    Подтверди оставшиеся листы на версии предпросмотра.\f

    Args:
        document_id: идентификатор документа.
        change: ревизия из предпросмотра.
        store: репозиторий операторской проверки.

    Returns:
        Сводка с актуальным состоянием экспорта.

    Raises:
        OcrError: версия устарела, нет скана, есть черновик или проверка недоступна.

    """
    return await store.verify_remaining(document_id, change.revision)


@router.get(
    "/api/documents/{document_id}/equipment.json",
    response_model=EquipmentExport,
    summary="Скачать утверждённую версию JSON",
    responses=REVIEW_ERRORS,
)
async def download(document_id: str, store: Reviews) -> Response:
    """
    Отдай утверждённую версию файла оборудования.\f

    Args:
        document_id: идентификатор документа.
        store: репозиторий выгрузок.

    Returns:
        Ответ с вложением equipment.json.

    Raises:
        OcrError: документ отсутствует или проверка ещё не завершена.

    """
    return Response(
        await store.export(document_id),
        media_type="application/json",
        headers={
            **NO_STORE,
            "Content-Disposition": 'attachment; filename="equipment.json"',
        },
    )
