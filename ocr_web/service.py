"""
Собери HTTP-приложение и кабинет оператора.

Точка сборки подключает репозитории PostgreSQL, маршруты, ограничения загрузки и
статические файлы.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles
from structlog.contextvars import bound_contextvars

from ._error_handlers import (
    error_response,
    register_exception_handlers,
    unexpected_error,
)
from ._http import UploadLimit
from ._logging import configure_logging
from ._pdf import MAX_BYTES
from ._routes import router
from ._settings import Settings
from .contracts import ErrorResponse
from .errors import WrongOriginError
from .postgres import (
    DocumentRepository,
    JobRepository,
    PostgresDatabase,
    ReviewRepository,
)


async def local_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """
    Проверь происхождение браузерного запроса и добавь защитные заголовки.

    Args:
        request: запрос клиента.
        call_next: следующий обработчик HTTP.

    Returns:
        Ответ приложения либо отказ для чужого Origin.

    """
    request_id = uuid4().hex
    with bound_contextvars(request_id=request_id):
        response = await _dispatch(request, call_next)
    response.headers["X-Request-Id"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


async def _dispatch(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """
    Проверь источник изменения и перехвати неожиданный сбой HTTP.

    Args:
        request: запрос, для которого уже назначен идентификатор.
        call_next: следующий обработчик HTTP.

    Returns:
        Ответ операции либо безопасный отказ с тем же идентификатором запроса.

    """
    origin = request.headers.get("origin")
    allowed_origin = f"{request.url.scheme}://{request.url.netloc}"
    if (
        request.method not in {"GET", "HEAD", "OPTIONS"}
        and origin
        and origin != allowed_origin
    ):
        return error_response(WrongOriginError())
    try:
        return await call_next(request)
    except Exception as error:  # noqa: BLE001 — граница HTTP-приложения.
        return unexpected_error(error)


def create_app(settings: Settings | None = None) -> FastAPI:
    """
    Собери HTTP-роль с репозиториями и статическим кабинетом.

    Args:
        settings: готовые настройки или None для чтения из окружения.

    Returns:
        Приложение FastAPI с подключёнными маршрутами и защитой загрузки.

    """
    config = settings or Settings()
    database = PostgresDatabase(config.database_url, config.data_dir)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        """
        Освободи соединения PostgreSQL при остановке приложения.

        Args:
            _: экземпляр приложения, не используемый в контексте.

        Yields:
            Управление приложению на время работы.

        """
        configure_logging()
        config.data_dir.mkdir(parents=True, exist_ok=True)
        try:
            await database.health()
            yield
        finally:
            await database.close()

    app = FastAPI(
        title="Спецификация из PDF",
        version="1",
        lifespan=lifespan,
        responses={status: {"model": ErrorResponse} for status in (422, 500, 503)},
    )
    app.add_middleware(UploadLimit, limit=MAX_BYTES + 1024 * 1024)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )
    app.mount(
        "/_app", StaticFiles(directory=config.frontend_dir / "_app", check_dir=False)
    )

    app.state.database = database
    app.state.documents = DocumentRepository(database)
    app.state.jobs = JobRepository(database)
    app.state.reviews = ReviewRepository(database)
    app.state.frontend_dir = config.frontend_dir
    app.middleware("http")(local_requests)
    register_exception_handlers(app)
    app.include_router(router)
    return app
