"""
Опиши отказы OCR и безопасные сообщения для оператора.

Сценарии и репозитории поднимают прикладные ошибки без зависимости от HTTP.
Единый обработчик использует их код, статус и публичное сообщение.
"""

from typing import ClassVar


class OcrError(Exception):
    """
    Передай отказ операции с отдельными сообщениями для клиента и журнала.

    Attributes:
        code: Стабильный код для клиента API.
        http_status: Статус HTTP-ответа.
        public_message: Сообщение, которое можно показать оператору.
        internal_message: Безопасная диагностическая причина для журнала.
        headers: Дополнительные заголовки ответа, если нужны.

    """

    code = "INTERNAL_ERROR"
    http_status = 500
    public_message = "Не удалось выполнить действие. Повторите запрос."
    headers: ClassVar[dict[str, str] | None] = None

    def __init__(self, internal_message: str | None = None) -> None:
        """
        Сохрани диагностическую причину.

        Args:
            internal_message: внутреннее описание без ключей и содержимого исходника.

        """
        self.internal_message = internal_message or self.public_message
        super().__init__(self.internal_message)


class InputError(OcrError):
    """Отклони некорректный запрос или исходный PDF."""

    code = "invalid_input"
    http_status = 422
    public_message = "Проверьте заполнение полей."


class InvalidQuantityError(InputError):
    """Попроси заполнить количество в читаемом формате."""

    public_message = "Укажите читаемое количество."


class PdfTooLargeError(InputError):
    """Отклони PDF за пределами ограничения загрузки."""

    code = "pdf_too_large"
    http_status = 413
    public_message = "Размер PDF ограничен 100 МБ."


class InvalidPdfError(InputError):
    """Отклони файл без заголовка PDF."""

    code = "invalid_pdf"
    public_message = "Загрузите файл в формате PDF."


class UnreadablePdfError(InvalidPdfError):
    """Сообщи, что PDF не удалось открыть."""

    public_message = "PDF повреждён или защищён паролем."


class PageLimitError(InputError):
    """Отклони PDF с недопустимым числом страниц."""

    code = "page_limit"
    public_message = "PDF должен содержать от 1 до 100 листов."


class InvalidCursorError(InputError):
    """Попроси обновить каталог после недействительного курсора."""

    code = "invalid_cursor"
    public_message = "Обновите список документов."


class DocumentError(OcrError):
    """Обозначь отказ при работе с документом или его файлами."""


class DocumentNotFoundError(DocumentError):
    """Сообщи, что запрошенный документ отсутствует."""

    code = "document_not_found"
    http_status = 404
    public_message = "Документ не найден."


class PageNotFoundError(DocumentError):
    """Сообщи, что в документе нет указанного листа."""

    code = "page_not_found"
    http_status = 404
    public_message = "Лист не найден."


class ScanNotFoundError(DocumentError):
    """Сообщи, что скан запрошенного листа пока недоступен."""

    code = "scan_not_found"
    http_status = 404
    public_message = "Скан листа пока недоступен."


class RetryUnavailableError(DocumentError):
    """Отклони повтор документа до завершения неудачной попытки."""

    code = "retry_unavailable"
    http_status = 409
    public_message = "Повтор доступен после сбоя."


class ReviewError(DocumentError):
    """Обозначь конфликт или нарушение правил проверки листа."""


class ReviewUnavailableError(ReviewError):
    """Отклони проверку до завершения распознавания."""

    code = "review_unavailable"
    http_status = 409
    public_message = "Сначала дождитесь распознавания."


class RereadUnavailableError(ReviewUnavailableError):
    """Отклони повтор листа, пока документ занят другой попыткой."""

    public_message = "Дождитесь завершения распознавания."


class StaleReviewError(ReviewError):
    """
    Сообщи о конфликте ревизии без раскрытия внутренних данных.

    Attributes:
        supplied: Ревизия, которую видел оператор.
        current: Актуальная ревизия документа.

    """

    code = "stale_review"
    http_status = 409
    public_message = "Документ изменился. Обновите страницу."

    def __init__(self, supplied: int, current: int) -> None:
        """
        Сохрани обе ревизии для диагностики.

        Args:
            supplied: версия из команды оператора.
            current: версия в базе.

        """
        self.supplied = supplied
        self.current = current
        super().__init__(f"Ревизия из команды {supplied}, текущая ревизия {current}.")


class DraftExistsError(ReviewError):
    """
    Попроси завершить правку перед подтверждением или новым распознаванием.

    Attributes:
        page: Номер листа с открытой формой.

    """

    code = "draft_exists"
    http_status = 409

    def __init__(self, page: int) -> None:
        """
        Укажи номер листа, на котором остался черновик.

        Args:
            page: лист с открытой формой.

        """
        self.page = page
        self.public_message = f"Сохраните или отмените правку на листе {page}."
        super().__init__()


class StaleDraftError(ReviewError):
    """Отклони действие с устаревшей версией формы."""

    code = "stale_draft"
    http_status = 409
    public_message = "Черновик изменился. Обновите страницу."


class WrongPageError(ReviewError):
    """Отклони позиции, принадлежащие другому листу."""

    code = "wrong_page"
    http_status = 422
    public_message = "Позиции должны относиться к этому листу."


class DuplicateItemError(ReviewError):
    """Отклони повторный идентификатор позиции."""

    code = "duplicate_item"
    http_status = 422
    public_message = "Номера записей должны быть уникальны."


class ReviewScanMissingError(ReviewError):
    """
    Запрети подтверждение без доступного скана.

    Attributes:
        page: Номер листа без JPEG.

    """

    code = "scan_not_found"
    http_status = 409

    def __init__(self, page: int) -> None:
        """
        Укажи, какой лист требуется проверить.

        Args:
            page: номер листа без JPEG.

        """
        self.page = page
        self.public_message = (
            f"Скан листа {page} недоступен. Проверьте этот лист перед подтверждением."
        )
        super().__init__()


class ExportUnavailableError(ReviewError):
    """Отклони выгрузку до подтверждения всех листов."""

    code = "export_unavailable"
    http_status = 409
    public_message = "Подтвердите все листы документа."


class ExportMissingError(ReviewError):
    """Сообщи о нарушении целостности готовой выгрузки."""

    def __init__(self) -> None:
        """Сохрани причину сбоя без содержимого выгрузки."""
        super().__init__("Утверждённая версия JSON отсутствует в базе.")


class StorageUnavailableError(OcrError):
    """Сообщи о сбое хранилища без адреса подключения и параметров запроса."""

    code = "storage_unavailable"
    http_status = 503
    public_message = "Хранилище недоступно. Повторите действие."


class FrontendMissingError(OcrError):
    """Попроси собрать веб-кабинет, если его файлы отсутствуют."""

    code = "frontend_missing"
    http_status = 503
    public_message = "Соберите веб-кабинет по инструкции запуска."


class WrongOriginError(OcrError):
    """Отклони изменение данных, отправленное из другого приложения."""

    code = "wrong_origin"
    http_status = 403
    public_message = "Откройте кабинет сервиса."


class WorkerError(OcrError):
    """Обозначь сбой блокировки фоновой обработки."""


class WorkerAlreadyRunningError(WorkerError):
    """Останови второй воркер, если блокировка уже занята."""

    def __init__(self) -> None:
        """Сохрани причину отказа запуска."""
        super().__init__("Обработчик OCR уже запущен для этой базы.")


class WorkerLeaseLostError(WorkerError):
    """Сообщи о потере соединения, удерживавшего блокировку воркера."""


class ProviderError(OcrError):
    """Сообщи об ошибке ответа OpenAI без содержимого запроса или ответа."""


class OpenAIUnavailableError(ProviderError):
    """Отметь ошибку доступа к модели, ключа или лимита."""
