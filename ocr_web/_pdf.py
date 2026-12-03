"""
Проверь PDF и подготовь лист к чтению.

HTTP-роль проверяет загружаемый документ, обработчик сохраняет JPEG и передаёт
размеченное изображение адаптеру Luna.
"""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import BinaryIO, TypedDict

import pypdfium2 as pdfium

from luna_ocr import PROMPT_PATH, extract, marked_image
from ocr_primitives import page_image

from .errors import (
    InvalidPdfError,
    OpenAIUnavailableError,
    PageLimitError,
    PdfTooLargeError,
    UnreadablePdfError,
)

MAX_BYTES = 100 * 1024 * 1024
MAX_PAGES = 100
PDF_LOCK = Lock()


class Reading(TypedDict):
    """
    Передай обработчику итог одного вызова распознавания.

    Attributes:
        status: Результат попытки.
        items: Позиции из ответа модели.
        cost_usd: Стоимость запроса в долларах США при наличии счётчиков.

    """

    status: str
    items: list[dict[str, object]]
    cost_usd: str | None


Reader = Callable[[int, str, str], Reading]


def luna_reader(page: int, image: str, prompt: str, *, key: str | None) -> Reading:
    """
    Адаптируй ответ Luna к формату фонового обработчика.

    Args:
        page: номер физического листа.
        image: размеченный JPEG в виде data URL.
        prompt: инструкция модели для документа.
        key: ключ OpenAI.

    Returns:
        Статус, найденные строки и доступная стоимость.

    Raises:
        OpenAIUnavailableError: ключ отсутствует или поставщик отклонил доступ.

    """
    if not key:
        raise OpenAIUnavailableError("Отсутствует ключ OpenAI.")
    result = extract(page, image, key, prompt)
    return Reading(
        status=result["status"], items=result["items"], cost_usd=result["cost_usd"]
    )


@dataclass(frozen=True, slots=True)
class PreparedPdf:
    """
    Передай метаданные PDF, готового к регистрации.

    Attributes:
        path: Временный файл, который можно перенести в хранилище.
        name: Очищенное имя файла.
        sha256: Хеш исходного содержимого.
        pages: Число физических листов.
        prompt: Инструкция модели на время обработки документа.

    """

    path: Path
    name: str
    sha256: str
    pages: int
    prompt: str


def prepare_upload(root: Path, stream: BinaryIO, filename: str) -> PreparedPdf:
    """
    Запиши и проверь временный PDF перед регистрацией.

    Args:
        root: корень файлового хранилища.
        stream: поток загруженного файла.
        filename: заявленное клиентом имя.

    Returns:
        Временный исходник, хеш, число листов и инструкция модели.

    Raises:
        OcrError: превышен размер, листов вне допустимого диапазона либо PDF
            повреждён или защищён.
        OSError: временный файл или инструкция недоступны для чтения и записи.

    """
    with NamedTemporaryFile(dir=root, suffix=".pdf", delete=False) as target:
        staged = Path(target.name)
    try:
        digest = _write_upload(staged, stream)
        pages = _pdf_page_count(staged)
        source_name = filename.replace("\\", "/").rsplit("/", 1)[-1]
        source_name = (
            re.sub(r"[\x00-\x1f\x7f]", "", source_name)[:200] or "document.pdf"
        )
        prompt = PROMPT_PATH.read_text(encoding="utf-8")
        return PreparedPdf(staged, source_name, digest, pages, prompt)
    except BaseException:
        staged.unlink(missing_ok=True)
        raise


def _write_upload(staged: Path, stream: BinaryIO) -> str:
    """
    Запиши PDF порциями и вычисли SHA‑256.

    Args:
        staged: путь записи.
        stream: поток исходных байтов.

    Returns:
        Шестнадцатеричный хеш содержимого.

    Raises:
        OcrError: файл превышает 100 МБ.

    """
    digest = hashlib.sha256()
    size = 0
    with staged.open("wb") as target:
        while chunk := stream.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_BYTES:
                raise PdfTooLargeError()
            digest.update(chunk)
            target.write(chunk)
    return digest.hexdigest()


def _pdf_page_count(staged: Path) -> int:
    """
    Проверь заголовок и возможность открыть PDF.

    Args:
        staged: временный исходник.

    Returns:
        Допустимое число физических листов.

    Raises:
        OcrError: PDF повреждён, защищён паролем, имеет неверный заголовок или
            недопустимое число листов.

    """
    with staged.open("rb") as source:
        if b"%PDF-" not in source.read(1024):
            raise InvalidPdfError()
    try:
        with PDF_LOCK, pdfium.PdfDocument(staged) as pdf:
            pages = len(pdf)
    except pdfium.PdfiumError as error:
        raise UnreadablePdfError() from error
    return _validate_page_count(pages)


def _validate_page_count(pages: int) -> int:
    """
    Отклони PDF за пределами допустимого числа листов.

    Args:
        pages: число физических листов.

    Returns:
        Проверенное число листов.

    Raises:
        OcrError: в PDF меньше одного или больше 100 листов.

    """
    if not 1 <= pages <= MAX_PAGES:
        raise PageLimitError()
    return pages


def render(directory: Path, page: int) -> str:
    """
    Сохрани скан для кабинета и сделай размеченную копию для Luna.

    Args:
        directory: каталог с исходным PDF.
        page: номер листа с единицы.

    Returns:
        Размеченное изображение в виде data URL.

    """
    with PDF_LOCK, pdfium.PdfDocument(directory / "source.pdf") as pdf:
        image = page_image(pdf, page, 220, max_side=2800)
    with image:
        staged = directory / f".page-{page}.jpg"
        image.save(staged, quality=92)
        staged.replace(directory / f"page-{page}.jpg")
        return marked_image(image)
