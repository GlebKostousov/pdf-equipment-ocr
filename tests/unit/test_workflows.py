"""
Проверь правила приёма PDF и операторской проверки без базы.

Сценарии покрывают отмену загрузки, происхождение правок и принадлежность позиций
листам.
"""

import asyncio
from io import BytesIO
from pathlib import Path
from threading import Event
from typing import BinaryIO

import pytest
from httpx import Client, MockTransport, Request, Response

from ocr_primitives import request_openai
from ocr_web import intake
from ocr_web._pdf import PreparedPdf
from ocr_web.contracts import Document, Item, PageReview
from ocr_web.errors import OpenAIUnavailableError, ProviderError, ReviewError
from ocr_web.review import review_page_items


def test_edited_detection_keeps_original_provenance_and_requires_confirmation() -> None:
    """Проверь, что правка сохраняет происхождение и требует отдельного подтверждения."""
    original = Item(id="p1-1", page=1, name="Клапан", quantity="2", quantity_raw="2*")
    changed = original.model_copy(
        update={"quantity": "3", "origin": "operator", "quantity_raw": "3"}
    )
    change = PageReview(revision=0, items=[changed], checked=True)

    items, checked = review_page_items(1, change, [original], [original], set())
    assert not checked
    assert (
        items[0].origin,
        items[0].quantity,
        items[0].quantity_raw,
        items[0].edited,
    ) == (
        "luna",
        "3",
        "2*",
        True,
    )
    saved = PageReview(revision=1, items=items, checked=True)
    assert review_page_items(1, saved, items, [original], set()) == (items, True)


@pytest.mark.parametrize(
    ("page", "other_ids", "code"),
    [(2, set(), "wrong_page"), (1, {"p1-1"}, "duplicate_item")],
)
def test_review_rejects_foreign_or_reused_positions(
    page: int, other_ids: set[str], code: str
) -> None:
    """
    Проверь отказ для чужого листа и повторного идентификатора позиции.

    Args:
        page: номер листа в проверяемой позиции.
        other_ids: идентификаторы, занятые на других листах.
        code: ожидаемый код ошибки.

    """
    item = Item(id="p1-1", page=page, name="Клапан", quantity="2")
    change = PageReview(revision=0, items=[item], checked=False)
    with pytest.raises(ReviewError) as caught:
        review_page_items(1, change, [], [], other_ids)
    assert (caught.value.http_status, caught.value.code) == (422, code)


async def _unexpected_registration(*_args: object) -> tuple[Document, bool]:
    """
    Останови сценарий, если отменённая загрузка дошла до регистрации.

    Args:
        *_args: аргументы, которые сценарий регистрации мог бы получить.

    Raises:
        AssertionError: регистрация вызвана после отмены.

    """
    raise AssertionError("Отменённая загрузка дошла до регистрации")


def test_cancelled_upload_discards_file_when_event_loop_shuts_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Проверь удаление PDF после отмены и закрытия цикла событий.

    Args:
        tmp_path: временный каталог.
        monkeypatch: фикстура подмены функции подготовки.

    """
    started, release = Event(), Event()
    path = tmp_path / "staged.pdf"

    def prepare(_root: Path, _stream: BinaryIO, _filename: str) -> PreparedPdf:
        """
        Дождись отмены перед записью временного файла.

        Args:
            _root: неиспользуемый корень тестового хранилища.
            _stream: неиспользуемый входной поток.
            _filename: неиспользуемое имя загрузки.

        Returns:
            Метаданные временного PDF, созданного после отмены.

        """
        started.set()
        assert release.wait(5)
        path.write_bytes(b"%PDF-1.4")
        return PreparedPdf(path, "sample.pdf", "fake", 1, "prompt")

    async def cancel_upload() -> None:
        """Отмени запрос после начала работы потока и разреши запись файла."""
        upload = asyncio.create_task(
            intake.accept_pdf(
                tmp_path, BytesIO(), "sample.pdf", _unexpected_registration
            )
        )
        try:
            assert await asyncio.to_thread(started.wait, 5)
            upload.cancel()
            with pytest.raises(asyncio.CancelledError):
                await upload
        finally:
            release.set()

    monkeypatch.setattr(intake, "prepare_upload", prepare)
    asyncio.run(cancel_upload())
    assert not path.exists()


@pytest.mark.parametrize(
    ("status", "expected_error"),
    [(429, OpenAIUnavailableError), (500, ProviderError)],
)
def test_provider_failure_keeps_status_without_response_body(
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    expected_error: type[ProviderError],
) -> None:
    """
    Проверь, что ответ OpenAI классифицируется без сохранения его тела.

    Args:
        monkeypatch: подмена транспорта OpenAI на локальный ответ.
        status: HTTP-статус, возвращаемый поставщиком.
        expected_error: точный тип ожидаемой ошибки OCR.

    """
    private_body = "model output may contain source text"

    def reject(_request: Request) -> Response:
        """
        Верни имитацию ответа OpenAI с внутренними данными.

        Args:
            _request: запрос, перехваченный тестовым транспортом.

        Returns:
            Ошибочный ответ с текстом, который должен быть скрыт.

        """
        return Response(status, text=private_body)

    with Client(transport=MockTransport(reject)) as client:
        monkeypatch.setattr("ocr_primitives.httpx.stream", client.stream)
        with pytest.raises(expected_error) as caught:
            request_openai({"input": "test fixture"}, "test-api-key")
    assert type(caught.value) is expected_error
    assert str(status) in caught.value.internal_message
    assert private_body not in caught.value.internal_message
