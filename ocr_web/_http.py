"""
Ограничь размер входящей загрузки на уровне ASGI.

Проверка защищает приём PDF и при известной длине, и при потоковой передаче тела.
"""

from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.formparsers import MultiPartException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ._error_handlers import error_response
from .errors import PdfTooLargeError


class UploadLimit:
    """
    Отсекай слишком большие запросы до передачи PDF на распознавание.

    Attributes:
        app: Следующее ASGI-приложение.
        limit: Предел размера тела запроса в байтах.

    """

    def __init__(self, app: ASGIApp, limit: int) -> None:
        """
        Настрой ограничение входящего запроса.

        Args:
            app: следующее ASGI-приложение.
            limit: предел размера тела в байтах.

        """
        self.app = app
        self.limit = limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """
        Пропусти запрос либо верни ответ о превышении размера.

        Args:
            scope: контекст ASGI-запроса.
            receive: чтение входящих событий.
            send: отправка исходящих событий.

        """
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"].rstrip("/") != "/api/documents"
        ):
            await self.app(scope, receive, send)
            return
        response = error_response(PdfTooLargeError())
        length = Headers(scope=scope).get("content-length", "")
        if length.isdigit() and int(length) > self.limit:
            await response(scope, receive, send)
            return
        body = _LimitedBody(scope, receive, send, response, self.limit)
        await self.app(scope, body.receive, body.send)


class _LimitedBody:
    """Считай принятые байты и согласуй ответ после превышения лимита."""

    def __init__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        response: JSONResponse,
        limit: int,
    ) -> None:
        """
        Подготовь ограничитель потокового тела.

        Args:
            scope: контекст запроса.
            receive: источник событий запроса.
            send: отправка событий ответа.
            response: подготовленный ответ 413.
            limit: предел тела в байтах.

        """
        self._scope = scope
        self._receive = receive
        self._send = send
        self._response = response
        self._limit = limit
        self._size = 0

    async def receive(self) -> Message:
        """
        Прочитай событие и учти накопленный размер.

        Returns:
            Очередное разрешённое ASGI-событие.

        Raises:
            MultiPartException: потоковая загрузка превысила размер.

        """
        message = await self._receive()
        if message["type"] == "http.request":
            self._size += len(message.get("body", b""))
            if self._size > self._limit:
                # Multipart-парсер закроет уже созданные временные файлы.
                raise MultiPartException("Upload body too large")
        return message

    async def send(self, message: Message) -> None:
        """
        Отправь ответ с учётом сработавшего ограничения.

        Args:
            message: исходящее событие ASGI.

        """
        if self._size <= self._limit:
            await self._send(message)
        elif message["type"] == "http.response.start":
            await self._response(self._scope, self._receive, self._send)
