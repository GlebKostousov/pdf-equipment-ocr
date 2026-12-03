"""
Подготовь страницу PDF и передай запрос поставщику OCR.

Здесь находятся низкоуровневые операции PDFium и отправка запроса на фиксированный адрес
OpenAI.
"""

from typing import Any, cast

import httpx
import pypdfium2 as pdfium
from PIL import Image

from ocr_web.errors import OpenAIUnavailableError, ProviderError


def page_image(
    doc: pdfium.PdfDocument, number: int, dpi: int, max_side: int | None = None
) -> Image.Image:
    """
    Отрисуй физический лист в оттенках серого.

    Args:
        doc: открытый PDF.
        number: номер листа с единицы.
        dpi: целевое разрешение в точках на дюйм.
        max_side: предел длинной стороны в пикселях при необходимости.

    Returns:
        Отдельная копия изображения, не зависящая от открытой страницы PDF.

    """
    page = doc[number - 1]
    try:
        scale = dpi / 72
        if max_side:
            scale = min(scale, max_side / max(page.get_size()))
        bitmap = page.render(scale=scale, grayscale=True)
        try:
            return cast(Image.Image, bitmap.to_pil().copy())
        finally:
            bitmap.close()
    finally:
        page.close()


def request_openai(payload: dict[str, Any], key: str) -> dict[str, Any]:
    """
    Отправь запрос в Responses API по фиксированному HTTPS-адресу.

    Args:
        payload: данные для Responses API.
        key: ключ для авторизации запроса.

    Returns:
        Декодированный объект ответа.

    Raises:
        OpenAIUnavailableError: OpenAI вернул 401, 403 или 429.
        ProviderError: запрос не выполнен либо сервер вернул ошибку или неверный JSON.

    """
    try:
        with httpx.stream(
            "POST",
            "https://api.openai.com/v1/responses",
            json=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            },
            timeout=120,
        ) as response:
            _check_provider_status(response.status_code)
            response.read()
            return cast(dict[str, Any], response.json())
    except (httpx.RequestError, ValueError) as error:
        raise ProviderError(f"Ошибка ответа OpenAI: {type(error).__name__}.") from error


def _check_provider_status(status: int) -> None:
    """
    Отклони ошибочный HTTP-статус без чтения тела ответа OpenAI.

    Args:
        status: HTTP-статус ответа поставщика.

    Raises:
        OpenAIUnavailableError: доступ или лимит блокирует распознавание.
        ProviderError: OpenAI вернул другой неуспешный статус.

    """
    if status in {401, 403, 429}:
        raise OpenAIUnavailableError(f"OpenAI вернул HTTP {status}.")
    if not 200 <= status < 300:
        raise ProviderError(f"OpenAI вернул HTTP {status}.")
