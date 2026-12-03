"""
Проверь совместную работу HTTP, PostgreSQL и JetStream.

Сценарии поднимают фоновые роли с тестовым адаптером распознавания и проверяют
последствия действий в реальном хранилище.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from threading import Event
from uuid import uuid4

import asyncpg
import nats
import pytest
from httpx import ASGITransport, AsyncClient
from nats.js.client import JetStreamContext
from nats.js.errors import NotFoundError
from sqlalchemy.engine import make_url

from ocr_web._http import UploadLimit
from ocr_web._pdf import Reader, Reading
from ocr_web._settings import QueueSettings, Settings
from ocr_web.postgres import (
    DocumentRepository,
    JobRepository,
    OutboxRepository,
    PostgresDatabase,
)
from ocr_web.runtime import run_relay, run_worker
from ocr_web.service import create_app
from tests.support import input_pdf


@pytest.mark.asyncio
async def test_http_errors_keep_public_codes_and_request_ids(
    migrated_database_url: str, tmp_path: Path
) -> None:
    """
    Проверь публичные ответы для ожидаемого отказа и неожиданного сбоя.

    Args:
        migrated_database_url: адрес настоящей изолированной базы.
        tmp_path: временный каталог для приложения.

    """
    app = create_app(Settings(database_url=migrated_database_url, data_dir=tmp_path))

    @app.get("/api/test-fault", include_in_schema=False)
    async def fail() -> None:
        """
        Воспроизведи неожиданный сбой с внутренними данными.

        Raises:
            RuntimeError: тестовый сбой, текст которого должен остаться вне ответа.

        """
        raise RuntimeError("private diagnostic sample")

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        responses = [
            await client.get("/api/documents/unknown"),
            await client.post("/api/documents"),
            await client.get("/api/test-fault"),
        ]
    assert [(result.status_code, result.json()["code"]) for result in responses] == [
        (404, "document_not_found"),
        (422, "invalid_input"),
        (500, "INTERNAL_ERROR"),
    ]
    assert responses[2].json() == {
        "code": "INTERNAL_ERROR",
        "message": "Не удалось выполнить действие. Повторите запрос.",
    }
    assert len({result.headers["X-Request-Id"] for result in responses}) == 3


@pytest.mark.asyncio
async def test_postgres_connection_failure_returns_safe_503(
    migrated_database_url: str, tmp_path: Path
) -> None:
    """
    Проверь преобразование ошибки драйвера на запросе к реальной базе.

    Args:
        migrated_database_url: адрес отдельной PostgreSQL.
        tmp_path: временный каталог приложения.

    """
    invalid_url = make_url(migrated_database_url).set(password="invalid-test-password")
    app = create_app(
        Settings(
            database_url=invalid_url.render_as_string(hide_password=False),
            data_dir=tmp_path,
        )
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            response = await client.get("/healthz")
    finally:
        await app.state.database.close()
    assert response.status_code == 503
    assert response.headers["X-Request-Id"]
    assert response.json() == {
        "code": "storage_unavailable",
        "message": "Хранилище недоступно. Повторите действие.",
    }


@pytest.fixture
def worker_settings(migrated_database_url: str, tmp_path: Path) -> QueueSettings:
    """
    Выдай настройки для изолированного сценария очереди.

    Args:
        migrated_database_url: адрес тестовой базы после миграций.
        tmp_path: временный каталог для PDF и сканов.

    Returns:
        Настройки с отдельными темой, потоком и именем подписки.

    """
    nats_url = os.environ.get("OCR_TEST_NATS_URL")
    if not nats_url:
        pytest.fail("Задайте OCR_TEST_NATS_URL для отдельного тестового JetStream")
    namespace = uuid4().hex
    return QueueSettings(
        database_url=migrated_database_url,
        nats_url=nats_url,
        data_dir=tmp_path,
        nats_stream=f"OCR_TEST_{namespace}",
        nats_subject=f"ocr.test.{namespace}.read",
        nats_consumer=f"ocr-worker-{namespace}",
    )


@asynccontextmanager
async def workers(settings: QueueSettings, reader: Reader) -> AsyncIterator[None]:
    """
    Запусти relay и воркер на время сценария и освободи ресурсы.

    Args:
        settings: настройки изолированной очереди и базы.
        reader: тестовый адаптер распознавания.

    Yields:
        Управление тестовому сценарию после создания потока.

    """
    stop = asyncio.Event()
    client = await nats.connect(settings.nats_url, connect_timeout=3)
    jetstream = client.jetstream()
    try:
        async with asyncio.timeout(15), asyncio.TaskGroup() as group:
            group.create_task(run_relay(settings, stop))
            await _wait_for_stream(jetstream, settings.nats_stream)
            group.create_task(run_worker(settings, stop, reader=reader))
            try:
                yield
            finally:
                stop.set()
    finally:
        try:
            await jetstream.delete_stream(settings.nats_stream)
        except NotFoundError:
            pass
        finally:
            await client.close()


async def _wait_for_stream(jetstream: JetStreamContext, name: str) -> None:
    """
    Дождись, пока поток заданий станет доступен.

    Args:
        jetstream: клиент тестового JetStream.
        name: имя выделенного потока.

    """
    while True:
        try:
            await jetstream.stream_info(name)
            return
        except NotFoundError:
            await asyncio.sleep(0.05)


async def count_records(settings: QueueSettings) -> tuple[int, int, int, int]:
    """
    Посчитай записи для проверки повторов и публикации.

    Args:
        settings: настройки подключения к выделенной базе.

    Returns:
        Число документов, команд outbox, подтверждённых публикаций и выгрузок.

    """
    url = make_url(settings.database_url).set(drivername="postgresql")
    conn = await asyncpg.connect(url.render_as_string(hide_password=False))
    try:
        record = await conn.fetchrow(
            """
            SELECT (SELECT count(*) FROM documents) AS documents,
                   (SELECT count(*) FROM ocr_outbox) AS outbox,
                   (SELECT count(published_at) FROM ocr_outbox) AS published,
                   (SELECT count(*) FROM exports) AS exports
            """
        )
        assert record is not None
        return (
            record["documents"],
            record["outbox"],
            record["published"],
            record["exports"],
        )
    finally:
        await conn.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("streamed", [False, True])
async def test_oversized_pdf_is_rejected_before_it_reaches_the_queue(
    worker_settings: QueueSettings, streamed: bool
) -> None:
    """
    Проверь, что превышение лимита возвращает 413 и не создаёт задание.

    Args:
        worker_settings: параметры изолированной базы.
        streamed: признак потоковой передачи без Content-Length.

    """
    app = create_app(worker_settings)
    app.add_middleware(UploadLimit, limit=1024)
    prefix = b'--part\r\nContent-Disposition: form-data; name="file"; filename="input.pdf"\r\n\r\n'
    body = b"%PDF-" + b"x" * 2048 + b"\r\n--part--\r\n"

    async def chunks() -> AsyncIterator[bytes]:
        """
        Передай слишком большой запрос отдельными порциями.

        Yields:
            Байты для проверки ограничения потокового тела.

        """
        yield prefix
        yield body

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        response = await client.post(
            "/api/documents",
            content=chunks() if streamed else prefix + body,
            headers={"content-type": "multipart/form-data; boundary=part"},
        )
    assert (response.status_code, response.json()["code"]) == (413, "pdf_too_large")
    assert await count_records(worker_settings) == (0, 0, 0, 0)


async def wait_for_review(
    client: AsyncClient, url: str, expected: str = "review"
) -> dict[str, object]:
    """
    Дождись ожидаемого состояния документа через HTTP.

    Args:
        client: клиент кабинета.
        url: адрес опроса документа.
        expected: ожидаемый статус.

    Returns:
        Сводка, полученная при достижении статуса.

    """
    try:
        async with asyncio.timeout(10):
            return await _await_document_status(client, url, expected)
    except TimeoutError:
        status = (await client.get(url)).json()
        pytest.fail(f"Документ не перешёл в состояние {expected}: {status}")


async def _await_document_status(
    client: AsyncClient, url: str, expected: str
) -> dict[str, object]:
    """
    Опрашивай документ, пока он не достигнет ожидаемого состояния.

    Args:
        client: клиент кабинета.
        url: адрес опроса состояния.
        expected: ожидаемый статус.

    Returns:
        Сводка из последнего успешного опроса.

    """
    while True:
        status: dict[str, object] = (await client.get(url)).raise_for_status().json()
        if status.get("status") == expected:
            return status
        _ensure_processing_not_failed(status)
        await asyncio.sleep(0.05)


def _ensure_processing_not_failed(status: dict[str, object]) -> None:
    """
    Заверши сценарий при неожиданном сбое обработки.

    Args:
        status: текущая сводка документа.

    """
    if status.get("status") == "failed":
        pytest.fail(f"Обработка документа завершилась ошибкой: {status}")


def _read_pages_in_sequence(
    calls: list[int], release_second: Event, page: int, _image: str, _prompt: str
) -> Reading:
    """
    Задержи второй лист до наблюдения первого результата.

    Args:
        calls: список вызовов адаптера.
        release_second: сигнал продолжения второго запроса.
        page: номер запрошенного листа.
        _image: неиспользуемый тестовый скан.
        _prompt: неиспользуемая инструкция модели.

    Returns:
        Синтетическая находка на запрошенном листе.

    Raises:
        TimeoutError: сценарий не освободил обработку следующего листа.

    """
    calls.append(page)
    if page == 2 and not release_second.wait(timeout=5):
        raise TimeoutError("Первый результат не сохранился до завершения пакета")
    items = [{"name": "Клапан", "quantity": "2*", "unit": "шт."}] if page == 1 else []
    return Reading(status="completed", items=items, cost_usd=None)


@pytest.mark.asyncio
async def test_one_queue_record_and_one_export_with_stale_confirmation(
    worker_settings: QueueSettings,
) -> None:
    """
    Проверь одну команду при дубле и одну выгрузку при конкурентном подтверждении.

    Args:
        worker_settings: настройки изолированного сценария.

    """
    calls: list[int] = []
    release_second = Event()

    read = partial(_read_pages_in_sequence, calls, release_second)

    app = create_app(worker_settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        pdf = input_pdf()
        uploads = await asyncio.gather(
            client.post("/api/documents", files={"file": ("sample.pdf", pdf)}),
            client.post("/api/documents", files={"file": ("copy.pdf", pdf)}),
        )
        assert sorted(result.status_code for result in uploads) == [200, 202]
        assert uploads[0].json()["id"] == uploads[1].json()["id"]
        url = next(
            result.headers["location"]
            for result in uploads
            if result.status_code == 202
        )
        assert await count_records(worker_settings) == (1, 1, 0, 0)
        assert (await client.get(url + "/equipment.json")).status_code == 409

        async with workers(worker_settings, read):
            try:
                async with asyncio.timeout(4):
                    while (await client.get(url)).json()["completed"] != 1:
                        await asyncio.sleep(0.05)
            finally:
                release_second.set()
            processed = await wait_for_review(client, url)
            assert (processed["completed"], processed["total"], sorted(calls)) == (
                2,
                2,
                [1, 2],
            )
        assert (await client.get(url + "/equipment.json")).status_code == 409
        verify_url = url + "/verify-remaining"
        preview = await client.get(verify_url + "/preview")
        preview.raise_for_status()
        assert preview.json() == {
            "revision": 0,
            "pages": [1, 2],
            "unavailable_pages": [],
        }

        page = (await client.get(url + "/pages/1")).raise_for_status().json()
        assert page["items"][0]["quantity_raw"] == "2*"
        reviewed = await client.put(
            url + "/pages/1/review",
            json={"revision": 0, "checked": True, "items": page["items"]},
        )
        assert (
            reviewed.raise_for_status().json()["checked"],
            reviewed.json()["revision"],
        ) == (
            1,
            1,
        )
        stale = await client.post(
            verify_url, json={"revision": preview.json()["revision"]}
        )
        assert (stale.status_code, stale.json()["code"]) == (409, "stale_review")
        assert await count_records(worker_settings) == (1, 1, 1, 0)
        remaining = (
            (await client.get(verify_url + "/preview")).raise_for_status().json()
        )
        assert remaining == {"revision": 1, "pages": [2], "unavailable_pages": []}

        ready = await client.post(verify_url, json={"revision": remaining["revision"]})
        result = ready.raise_for_status().json()
        assert (result["status"], result["checked"], result["revision"]) == (
            "ready",
            2,
            2,
        )
        exported = (await client.get(url + "/equipment.json")).raise_for_status()
        equipment = exported.json()["items"]
        assert [(row["name"], row["quantity"]) for row in equipment] == [
            ("Клапан", "2")
        ]
        assert equipment[0]["source"]["quantity_raw"] == "2*"

        replay = await client.post(verify_url, json={"revision": result["revision"]})
        assert replay.raise_for_status().json()["revision"] == result["revision"]
        assert (await client.get(url + "/equipment.json")).content == exported.content
        assert await count_records(worker_settings) == (1, 1, 1, 1)

        audit = (await client.get(url + "/audit")).raise_for_status().json()
        operator_events = [
            entry for entry in audit if entry["actor"] == "local_operator"
        ]
        assert [
            (entry["action"], entry["revision"], entry["page"])
            for entry in operator_events
        ] == [
            ("upload", 0, None),
            ("save_review", 1, 1),
            ("verify_remaining", 2, None),
        ]
        assert all(entry["at"] for entry in operator_events)


@pytest.mark.asyncio
async def test_reread_only_selected_page_and_keep_previous_items_on_error(
    worker_settings: QueueSettings,
) -> None:
    """
    Проверь повтор выбранного листа и сохранение прежних позиций при сбое.

    Args:
        worker_settings: настройки изолированного сценария.

    """
    calls: list[int] = []
    updated = Event()
    fail = Event()

    def read(page: int, _image: str, _prompt: str) -> Reading:
        """
        Верни разные исходы первого распознавания и повторной попытки.

        Args:
            page: номер листа.
            _image: неиспользуемый скан.
            _prompt: неиспользуемая инструкция.

        Returns:
            Тестовый результат очередного чтения.

        """
        calls.append(page)
        if fail.is_set():
            return Reading(status="error", items=[], cost_usd=None)
        name = f"Клапан {page}" if not updated.is_set() else "Новый клапан"
        return Reading(
            status="completed", items=[{"name": name, "quantity": "2"}], cost_usd=None
        )

    app = create_app(worker_settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
        workers(worker_settings, read),
    ):
        uploaded = (
            await client.post(
                "/api/documents", files={"file": ("sample.pdf", input_pdf())}
            )
        ).raise_for_status()
        url = uploaded.headers["location"]
        await wait_for_review(client, url)
        ready = (
            (await client.post(url + "/verify-remaining", json={"revision": 0}))
            .raise_for_status()
            .json()
        )
        original = (await client.get(url + "/pages/1")).raise_for_status().json()
        neighbor = (await client.get(url + "/pages/2")).raise_for_status().json()
        fail.set()
        command = url + "/pages/1/reread"
        queue = await client.post(command, json={"revision": ready["revision"]})
        assert queue.status_code == 202
        assert (queue.json()["checked"], queue.json()["completed"]) == (1, 1)
        failed = await wait_for_review(client, url, "failed")
        snapshot = (await client.get(url + "/review")).raise_for_status().json()
        assert snapshot["pages"][0]["items"] == original["items"]
        assert snapshot["pages"][0]["observed_items"] == original["observed_items"]
        assert snapshot["pages"][1] == neighbor
        assert (await client.get(url + "/equipment.json")).status_code == 409
        fail.clear()
        updated.set()
        assert (
            await client.post(command, json={"revision": failed["revision"]})
        ).status_code == 202
        await wait_for_review(client, url)
        result = (await client.get(url + "/review")).raise_for_status().json()
        assert result["pages"][0]["items"][0]["name"] == "Новый клапан"
        assert not result["pages"][0]["checked"]
        assert result["pages"][1] == neighbor
        assert sorted(calls[:2]) == [1, 2]
        assert calls[2:] == [1, 1]


@pytest.mark.asyncio
async def test_draft_token_rejects_stale_autosave_and_cancel(
    worker_settings: QueueSettings,
) -> None:
    """
    Проверь защиту формы от запоздалого автосохранения и удаления.

    Args:
        worker_settings: настройки изолированного сценария.

    """

    def read(_page: int, _image: str, _prompt: str) -> Reading:
        """
        Подготовь ответ модели для сценария черновиков.

        Args:
            _page: неиспользуемый номер листа.
            _image: неиспользуемый скан.
            _prompt: неиспользуемая инструкция.

        Returns:
            Контролируемый результат распознавания.

        """
        return Reading(status="completed", items=[], cost_usd=None)

    app = create_app(worker_settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client,
    ):
        uploaded = (
            await client.post(
                "/api/documents",
                files={"file": ("sample.pdf", input_pdf())},
            )
        ).raise_for_status()
        url = uploaded.headers["location"]
        async with workers(worker_settings, read):
            await wait_for_review(client, url)
        draft = {
            "revision": 0,
            "page": 1,
            "item_id": "manual-a",
            "new_item": True,
            "values": {"name": "Клапан", "quantity": "2"},
        }
        first = (await client.put(url + "/draft", json=draft)).raise_for_status().json()
        conflict = await client.put(url + "/draft", json=draft)
        assert (conflict.status_code, conflict.json()["code"]) == (409, "stale_draft")
        new = {**first, "values": {**first["values"], "quantity": "7"}}
        second = (await client.put(url + "/draft", json=new)).raise_for_status().json()
        assert second["draft_token"] != first["draft_token"]
        canceled = await client.delete(
            url + "/draft",
            params={
                "revision": 0,
                "draft_token": first["draft_token"],
            },
        )
        assert canceled.status_code == 409
        snapshot = (await client.get(url + "/review")).raise_for_status().json()
        assert snapshot["draft"] == second
        assert (
            await client.post(url + "/verify-remaining", json={"revision": 0})
        ).status_code == 409
        saved = (
            await client.put(
                url + "/pages/1/review",
                json={
                    "revision": 0,
                    "draft_token": second["draft_token"],
                    "checked": False,
                    "items": [{"id": "manual-a", "page": 1, **second["values"]}],
                },
            )
        ).raise_for_status()
        assert saved.json()["revision"] == 1
        assert (await client.get(url + "/review")).json()["draft"] is None


@pytest.mark.asyncio
async def test_processing_redelivery_becomes_retryable(
    worker_settings: QueueSettings,
) -> None:
    """
    Проверь переход в состояние повтора при повторной доставке прерванного задания.

    Args:
        worker_settings: настройки изолированного сценария.

    """
    database = PostgresDatabase(worker_settings.database_url, worker_settings.data_dir)
    jobs = JobRepository(database)
    outbox = OutboxRepository(database)
    documents = DocumentRepository(database)
    app = create_app(worker_settings)
    try:
        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://testserver",
            ) as client,
        ):
            response = (
                await client.post(
                    "/api/documents",
                    files={"file": ("sample.pdf", input_pdf())},
                )
            ).raise_for_status()
            ident = response.json()["id"]
            (command,) = await outbox.outbox()
            async with jobs.worker_lease() as check_lease:
                await check_lease()
                assert await jobs.claim(ident, command.generation)
                assert await jobs.claim(ident, command.generation - 1) is None
                assert (await documents.get(ident)).status == "processing"
                assert await jobs.claim(ident, command.generation) is None
                assert (await documents.get(ident)).status == "failed"
            retried = (
                await client.post(response.headers["location"] + "/retry")
            ).raise_for_status()
            assert retried.json()["status"] == "queued"
    finally:
        await database.close()
