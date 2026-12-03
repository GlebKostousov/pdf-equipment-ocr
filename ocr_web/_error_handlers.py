"""
Преобразуй отказы HTTP-роли в безопасные ответы.

Кабинет получает стабильный код и сообщение. Журнал связывает отказ
с запросом и хранит диагностику отдельно от ответа.
"""

from pathlib import Path
from traceback import extract_tb

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .contracts import ErrorResponse
from .errors import InputError, InvalidQuantityError, OcrError

LOG = structlog.get_logger()


def register_exception_handlers(app: FastAPI) -> None:
    """
    Подключи обработчики ожидаемых ошибок HTTP.

    Args:
        app: приложение, которое отдаёт API и кабинет.

    """
    app.add_exception_handler(OcrError, _domain_error)
    app.add_exception_handler(RequestValidationError, _invalid_input)
    app.add_exception_handler(HTTPException, _http_error)


def error_response(error: OcrError) -> JSONResponse:
    """
    Сформируй ответ без внутреннего сообщения и причин исключения.

    Args:
        error: ошибка с публичным сообщением, кодом и статусом.

    Returns:
        JSON-ответ с безопасными полями.

    """
    return JSONResponse(
        ErrorResponse(code=error.code, message=error.public_message).model_dump(),
        status_code=error.http_status,
        headers=error.headers,
    )


def unexpected_error(error: Exception) -> JSONResponse:
    """
    Запиши место неожиданного сбоя и верни безопасный ответ 500.

    Args:
        error: исключение, вышедшее за границу HTTP-обработчика.

    Returns:
        Ответ с кодом INTERNAL_ERROR.

    """
    LOG.error(
        "api.request_failed",
        error_type=type(error).__name__,
        stack=[
            f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}"
            for frame in extract_tb(error.__traceback__)
        ],
    )
    return error_response(OcrError())


async def _domain_error(_request: Request, error: Exception) -> JSONResponse:
    """
    Запиши ожидаемый отказ и примени его публичное представление.

    Args:
        _request: запрос, тело которого не используется.
        error: исключение из зарегистрированной иерархии OCR.

    Returns:
        Ответ с кодом, сообщением и статусом ошибки.

    """
    if not isinstance(error, OcrError):
        return unexpected_error(error)
    log = LOG.error if error.http_status >= 500 else LOG.warning
    log(
        "app.domain_error",
        error_code=error.code,
        status_code=error.http_status,
        error_type=type(error).__name__,
        internal_message=error.internal_message,
    )
    return error_response(error)


async def _invalid_input(_request: Request, error: Exception) -> JSONResponse:
    """
    Верни безопасную подсказку для ошибки проверки запроса.

    Args:
        _request: запрос, тело которого не используется.
        error: ошибка проверки FastAPI.

    Returns:
        Ответ 422 с подсказкой для количества или остальных полей.

    """
    if not isinstance(error, RequestValidationError):
        return unexpected_error(error)
    entries = error.errors()
    location = entries[0].get("loc", ()) if entries else ()
    problem = (
        InvalidQuantityError()
        if location and location[-1] == "quantity"
        else InputError()
    )
    return error_response(problem)


async def _http_error(_request: Request, error: Exception) -> JSONResponse:
    """
    Сохрани статус ошибки маршрутизации без передачи исходных деталей.

    Args:
        _request: запрос, тело которого не используется.
        error: исключение Starlette с HTTP-статусом и заголовками.

    Returns:
        Безопасный ответ со статусом и заголовками исходной ошибки.

    """
    if not isinstance(error, HTTPException):
        return unexpected_error(error)
    return JSONResponse(
        ErrorResponse(code="http_error", message="Запрос не выполнен.").model_dump(),
        status_code=error.status_code,
        headers=error.headers,
    )
