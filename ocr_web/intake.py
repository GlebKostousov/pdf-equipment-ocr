"""
Подготовь PDF к регистрации и освободи временный файл.

Сценарий вызывает проверку PDF в потоке и передаёт готовый исходник функции регистрации.
Очистка учитывает отмену запроса.
"""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from threading import Lock
from typing import BinaryIO

from ._pdf import PreparedPdf, prepare_upload
from .contracts import Document

type RegisterPdf = Callable[
    [Path, str, str, int, str], Awaitable[tuple[Document, bool]]
]


async def accept_pdf(
    root: Path, stream: BinaryIO, filename: str, register: RegisterPdf
) -> tuple[Document, bool]:
    """
    Проверь PDF и передай его на регистрацию.

    Args:
        root: корень файлового хранилища.
        stream: поток загруженного файла.
        filename: исходное имя.
        register: операция переноса и регистрации проверенного файла.

    Returns:
        Сводка и признак создания документа.

    Raises:
        OcrError: исходник не прошёл проверку или регистрация отклонена.

    """
    pdf = await _prepare_pdf(root, stream, filename)
    try:
        return await register(pdf.path, pdf.name, pdf.sha256, pdf.pages, pdf.prompt)
    finally:
        pdf.path.unlink(missing_ok=True)


async def _prepare_pdf(root: Path, stream: BinaryIO, filename: str) -> PreparedPdf:
    """
    Подготовь исходник в отдельном потоке с учётом отмены.

    Args:
        root: корень файлового хранилища.
        stream: поток загруженного файла.
        filename: имя исходника.

    Returns:
        Проверенный временный PDF и его метаданные.

    Raises:
        CancelledError: запрос отменён, временный файл удаляется при завершении записи.

    """
    preparation = _UploadPreparation()
    try:
        return await asyncio.to_thread(preparation.run, root, stream, filename)
    except asyncio.CancelledError:
        preparation.cancel()
        raise


class _UploadPreparation:
    """
    Согласуй владение временным файлом между запросом и потоком.

    Attributes:
        _lock: Блокировка передачи владения.
        _cancelled: Запрос уже отменён.
        _path: Файл, который поток успел записать.

    """

    def __init__(self) -> None:
        """Создай состояние передачи временного файла."""
        self._lock = Lock()
        self._cancelled = False
        self._path: Path | None = None

    def run(self, root: Path, stream: BinaryIO, filename: str) -> PreparedPdf:
        """
        Подготовь PDF и удали его, если запрос уже отменён.

        Args:
            root: корень файлового хранилища.
            stream: поток загрузки.
            filename: имя исходника.

        Returns:
            Метаданные проверенного PDF.

        """
        pdf = prepare_upload(root, stream, filename)
        with self._lock:
            if self._cancelled:
                pdf.path.unlink(missing_ok=True)
            else:
                self._path = pdf.path
        return pdf

    def cancel(self) -> None:
        """Отметь отмену и удали файл, если запись завершилась."""
        with self._lock:
            self._cancelled = True
            if self._path is not None:
                self._path.unlink(missing_ok=True)
