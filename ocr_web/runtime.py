"""
Запусти публикацию outbox или обработку команд JetStream.

Relay переносит команды из PostgreSQL. Воркер владеет блокировкой обработки, распознаёт
листы и подтверждает доставку после сохранения результата.
"""

import argparse
import asyncio
import signal
import time
from collections.abc import Awaitable, Callable
from functools import partial
from itertools import batched
from pathlib import Path
from uuid import UUID

import nats
import pypdfium2 as pdfium
import structlog
from faststream import AckPolicy
from faststream.nats import JStream, NatsBroker, NatsMessage, PullSub
from nats.errors import Error as NatsError
from nats.js.api import ConsumerConfig, RetentionPolicy, StorageType, StreamConfig
from nats.js.client import JetStreamContext
from nats.js.errors import NotFoundError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ._logging import configure_logging
from ._pdf import Reader, Reading, luna_reader, render
from ._settings import QueueSettings, WorkerSettings
from .contracts import Item
from .errors import (
    OcrError,
    OpenAIUnavailableError,
    ProviderError,
    StorageUnavailableError,
    WorkerLeaseLostError,
)
from .postgres import (
    JobRepository,
    LeaseCheck,
    OutboxRepository,
    PostgresDatabase,
)

LOG = structlog.get_logger()


class ReadCommand(BaseModel):
    """
    Передай воркеру команду распознавания документа.

    Attributes:
        version: Версия формата сообщения.
        document_id: Идентификатор PDF.
        generation: Номер логической попытки.

    """

    model_config = ConfigDict(extra="forbid")

    version: int = Field(default=1, ge=1, le=1)
    document_id: UUID
    generation: int = Field(ge=0)


async def _pause(stop: asyncio.Event, seconds: float) -> None:
    """
    Дождись остановки или истечения паузы.

    Args:
        stop: сигнал завершения процесса.
        seconds: максимальная пауза в секундах.

    """
    try:
        await asyncio.wait_for(stop.wait(), timeout=seconds)
    except TimeoutError:
        pass


async def run_relay(settings: QueueSettings, stop: asyncio.Event) -> None:
    """
    Публикуй команды до запроса остановки роли.

    Args:
        settings: адреса PostgreSQL и JetStream и параметры очереди.
        stop: сигнал остановки.

    """
    database = PostgresDatabase(settings.database_url, settings.data_dir)
    store = OutboxRepository(database)
    try:
        connection = await nats.connect(settings.nats_url, name="ocr-relay")
        try:
            js = connection.jetstream()
            await _ensure_stream(js, settings)
            await _relay_loop(store, js, settings, stop)
        finally:
            _clear_ready_file(settings)
            await connection.close()
    finally:
        await database.close()


async def _ensure_stream(js: JetStreamContext, settings: QueueSettings) -> None:
    """
    Создай поток заданий, если его ещё нет.

    Args:
        js: клиент JetStream.
        settings: имя потока и тема команд.

    """
    try:
        await js.stream_info(settings.nats_stream)
    except NotFoundError:
        await js.add_stream(
            StreamConfig(
                name=settings.nats_stream,
                subjects=[settings.nats_subject],
                retention=RetentionPolicy.WORK_QUEUE,
                storage=StorageType.FILE,
                duplicate_window=120,
            )
        )


async def _relay_loop(
    store: OutboxRepository,
    js: JetStreamContext,
    settings: QueueSettings,
    stop: asyncio.Event,
) -> None:
    """
    Опрашивай исходящую очередь до остановки.

    Args:
        store: репозиторий ожидающих команд.
        js: клиент публикации.
        settings: настройки JetStream и готовности.
        stop: сигнал остановки.

    """
    while not stop.is_set():
        await _relay_once(store, js, settings)
        await _pause(stop, 0.6)


async def _relay_once(
    store: OutboxRepository, js: JetStreamContext, settings: QueueSettings
) -> None:
    """
    Опубликуй одну порцию и отметь готовность после успеха.

    Args:
        store: репозиторий очереди.
        js: клиент публикации.
        settings: настройки канала и файла готовности.

    """
    try:
        await _publish_outbox(store, js, settings)
    except (StorageUnavailableError, NatsError, OSError) as error:
        LOG.warning("relay.publish_failed", error_type=type(error).__name__)
        return
    if settings.ready_file:
        settings.ready_file.touch()


async def _publish_outbox(
    store: OutboxRepository, js: JetStreamContext, settings: QueueSettings
) -> None:
    """
    Подтверди каждую команду в БД после подтверждения JetStream.

    Args:
        store: репозиторий ожидающих команд.
        js: клиент публикации.
        settings: поток и тема команд.

    """
    for event in await store.outbox():
        command = ReadCommand(
            document_id=UUID(event.document_id), generation=event.generation
        )
        await js.publish(
            settings.nats_subject,
            command.model_dump_json().encode(),
            stream=settings.nats_stream,
            headers={"Nats-Msg-Id": str(event.id)},
        )
        await store.mark_published(event.id)


def _clear_ready_file(settings: QueueSettings) -> None:
    """
    Удали файловую отметку готовности при остановке.

    Args:
        settings: настройки с необязательным путём отметки.

    """
    if settings.ready_file:
        settings.ready_file.unlink(missing_ok=True)


async def _read_page(
    reader: Reader, directory: Path, page: int, prompt: str
) -> Reading:
    """
    Распознай лист и преврати сбой поставщика в статус попытки.

    Args:
        reader: адаптер распознавания.
        directory: каталог с исходным PDF.
        page: номер физического листа.
        prompt: инструкция модели.

    Returns:
        Статус попытки, позиции и доступная стоимость.

    """
    try:
        image = await asyncio.to_thread(render, directory, page)
        return await asyncio.to_thread(reader, page, image, prompt)
    except (
        ProviderError,
        pdfium.PdfiumError,
        OSError,
        KeyError,
        TypeError,
        ValueError,
    ) as error:
        LOG.warning(
            "worker.page_read_failed",
            document_id=directory.name,
            page=page,
            error_type=type(error).__name__,
            reason=error.internal_message if isinstance(error, OcrError) else None,
        )
        status = (
            "provider_unavailable"
            if isinstance(error, OpenAIUnavailableError)
            else "error"
        )
        return {"status": status, "items": [], "cost_usd": None}


def _accepted_items(page: int, result: Reading) -> tuple[list[Item] | None, int]:
    """
    Подготовь принятые позиции успешной попытки.

    Args:
        page: номер листа.
        result: результат адаптера OCR.

    Returns:
        Проверенные позиции и число отклонённых строк. При сбое вместо списка
        возвращается None.

    """
    if result["status"] != "completed":
        return None, 0
    return _validate_rows(page, result["items"])


def _validate_rows(
    page: int, candidates: list[dict[str, object]]
) -> tuple[list[Item], int]:
    """
    Присвой позициям идентификаторы листа и проверь их.

    Args:
        page: номер листа в PDF.
        candidates: строки, полученные от модели.

    Returns:
        Допущенные позиции и число отклонённых кандидатов.

    """
    rows = []
    rejected = 0
    for index, row in enumerate(candidates, start=1):
        try:
            item = Item.model_validate({**row, "id": f"p{page}-{index}", "page": page})
            item.check_geometry()
            rows.append(item)
        except (ValidationError, ValueError):
            rejected += 1
    return rows, rejected


async def _read_and_record(
    store: JobRepository,
    reader: Reader,
    command: ReadCommand,
    prompt: str,
    page: int,
    check_lease: LeaseCheck,
) -> str:
    """
    Распознай лист и сохрани результат текущего поколения.

    Args:
        store: репозиторий заданий.
        reader: адаптер OCR.
        command: команда с документом и поколением.
        prompt: инструкция модели.
        page: номер листа.
        check_lease: проверка блокировки воркера.

    Returns:
        Статус попытки распознавания.

    """
    ident = command.document_id.hex
    result = await _read_page(reader, store.directory(ident), page, prompt)
    rows, rejected = _accepted_items(page, result)
    await _write_page_with_retry(
        partial(
            store.page_result,
            ident,
            page,
            rows,
            rejected,
            result["cost_usd"],
            generation=command.generation,
        ),
        check_lease,
    )
    return result["status"]


async def _write_page_with_retry(
    write: Callable[[], Awaitable[None]], check_lease: LeaseCheck
) -> None:
    """
    Повтори запись при временной ошибке PostgreSQL.

    Args:
        write: операция сохранения результата.
        check_lease: проверка блокировки перед записью.

    Raises:
        StorageUnavailableError: последняя попытка сохранения завершилась ошибкой.
        WorkerLeaseLostError: воркер утратил право записи.

    """
    for _ in range(2):
        await check_lease()
        try:
            await write()
            return
        except StorageUnavailableError:
            await asyncio.sleep(0.5)
    await check_lease()
    await write()


async def _read_document(
    store: JobRepository,
    reader: Reader,
    command: ReadCommand,
    prompt: str,
    stop: asyncio.Event,
    check_lease: LeaseCheck,
) -> str | None:
    """
    Обработай незавершённые листы пачками по четыре.

    Args:
        store: репозиторий заданий.
        reader: адаптер OCR.
        command: команда обработки.
        prompt: инструкция модели.
        stop: сигнал остановки.
        check_lease: проверка права воркера на обработку.

    Returns:
        Причина досрочной остановки либо None.

    """
    for batch in batched(await store.unfinished(command.document_id.hex), 4):
        error = await _read_batch(
            store, reader, command, prompt, batch, stop, check_lease
        )
        if error:
            return error
    return None


async def _read_batch(
    store: JobRepository,
    reader: Reader,
    command: ReadCommand,
    prompt: str,
    batch: tuple[int, ...],
    stop: asyncio.Event,
    check_lease: LeaseCheck,
) -> str | None:
    """
    Распознай одну пачку листов параллельно.

    Args:
        store: репозиторий заданий.
        reader: адаптер OCR.
        command: команда текущей попытки.
        prompt: инструкция модели.
        batch: номера листов пачки.
        stop: сигнал остановки.
        check_lease: проверка права воркера на обработку.

    Returns:
        Сообщение при остановке или недоступности OpenAI, иначе None.

    """
    if stop.is_set():
        return "Обработка остановлена. Повторите незавершённые листы."
    await check_lease()
    results = await asyncio.gather(
        *(
            _read_and_record(store, reader, command, prompt, page, check_lease)
            for page in batch
        ),
        return_exceptions=True,
    )
    _raise_batch_error(results)
    if "provider_unavailable" in results:
        return "OpenAI недоступен. Проверьте ключ, доступ к модели и лимиты."
    return None


def _raise_batch_error(results: list[str | BaseException]) -> None:
    """
    Передай первый сбой выполнения пачки вызывающему коду.

    Args:
        results: статусы и исключения завершённых задач.

    Raises:
        BaseException: одна из задач завершилась исключением.

    """
    for result in results:
        if isinstance(result, BaseException):
            raise result


async def _keep_delivery(msg: NatsMessage) -> None:
    """
    Продлевай ожидание подтверждения сообщения каждые 20 секунд.

    Args:
        msg: доставка JetStream, которую ещё обрабатывает воркер.

    """
    while True:
        await asyncio.sleep(20)
        try:
            await msg.raw_message.in_progress()
        except NatsError as error:
            LOG.warning(
                "worker.delivery_keepalive_failed", error_type=type(error).__name__
            )


async def _handle(
    store: JobRepository,
    reader: Reader,
    command: ReadCommand,
    stop: asyncio.Event,
    check_lease: LeaseCheck,
) -> bool:
    """
    Прими команду, сохрани результаты и верни решение о подтверждении.

    Args:
        store: репозиторий заданий.
        reader: адаптер OCR.
        command: команда JetStream.
        stop: сигнал остановки.
        check_lease: проверка блокировки воркера.

    Returns:
        Признак того, что доставку можно подтвердить.

    """
    ident = command.document_id.hex
    await check_lease()
    prompt = await store.claim(ident, command.generation)
    if prompt is None:
        return True
    started = time.monotonic()
    LOG.info("worker.started", document_id=ident, generation=command.generation)
    error = await _read_with_error(store, reader, command, prompt, stop, check_lease)
    return await _finish_document(store, command, error, started, stop, check_lease)


async def _read_with_error(
    store: JobRepository,
    reader: Reader,
    command: ReadCommand,
    prompt: str,
    stop: asyncio.Event,
    check_lease: LeaseCheck,
) -> str | None:
    """
    Преобразуй сбой распознавания документа в сообщение для кабинета.

    Args:
        store: репозиторий заданий.
        reader: адаптер OCR.
        command: команда текущей попытки.
        prompt: инструкция модели.
        stop: сигнал остановки.
        check_lease: проверка блокировки воркера.

    Returns:
        Причина остановки при сбое либо None.

    Raises:
        WorkerLeaseLostError: воркер утратил право обработки и должен остановиться.

    """
    try:
        return await _read_document(store, reader, command, prompt, stop, check_lease)
    except StorageUnavailableError as fault:
        LOG.error(
            "worker.processing_failed",
            document_id=command.document_id.hex,
            error_type=type(fault).__name__,
        )
        return "Сбой обработки. Повторите незавершённые листы."


async def _finish_document(
    store: JobRepository,
    command: ReadCommand,
    error: str | None,
    started: float,
    stop: asyncio.Event,
    check_lease: LeaseCheck,
) -> bool:
    """
    Повторяй фиксацию итога до успеха или остановки.

    Args:
        store: репозиторий заданий.
        command: команда текущей попытки.
        error: сообщение о сбое, если есть.
        started: монотонная отметка начала.
        stop: сигнал остановки.
        check_lease: проверка блокировки воркера.

    Returns:
        Признак, что итог зафиксирован и можно подтвердить доставку.

    """
    while not await _finish_attempt(store, command, error, started, check_lease):
        if stop.is_set():
            return False
        await _pause(stop, 0.6)
    return True


async def _finish_attempt(
    store: JobRepository,
    command: ReadCommand,
    error: str | None,
    started: float,
    check_lease: LeaseCheck,
) -> bool:
    """
    Попробуй сохранить итог и запиши длительность обработки.

    Args:
        store: репозиторий заданий.
        command: команда текущей попытки.
        error: сообщение о сбое, если есть.
        started: монотонная отметка начала.
        check_lease: проверка блокировки воркера.

    Returns:
        Признак успешной фиксации.

    """
    ident = command.document_id.hex
    await check_lease()
    try:
        await store.finish(ident, error, generation=command.generation)
    except StorageUnavailableError as fault:
        LOG.warning(
            "worker.finish_failed", document_id=ident, error_type=type(fault).__name__
        )
        return False
    LOG.info(
        "worker.finished",
        document_id=ident,
        generation=command.generation,
        seconds=round(time.monotonic() - started, 2),
    )
    return True


async def run_worker(
    settings: QueueSettings, stop: asyncio.Event, reader: Reader
) -> None:
    """
    Удерживай блокировку и запускай обработку заданий до остановки.

    Args:
        settings: настройки БД, JetStream и готовности.
        stop: сигнал остановки.
        reader: адаптер распознавания листов.

    Raises:
        WorkerAlreadyRunningError: для этой базы уже запущен воркер.

    """
    database = PostgresDatabase(settings.database_url, settings.data_dir)
    store = JobRepository(database)
    try:
        async with store.worker_lease() as check_lease:
            await _serve_worker(settings, store, reader, stop, check_lease)
    finally:
        _clear_ready_file(settings)
        await database.close()


async def _serve_worker(
    settings: QueueSettings,
    store: JobRepository,
    reader: Reader,
    stop: asyncio.Event,
    check_lease: LeaseCheck,
) -> None:
    """
    Восстанови прерванные задания и обслуживай очередь.

    Args:
        settings: настройки брокера и файла готовности.
        store: репозиторий заданий.
        reader: адаптер OCR.
        stop: сигнал остановки.
        check_lease: проверка права воркера на обработку.

    """
    broker = NatsBroker(settings.nats_url, name="ocr-worker", graceful_timeout=145)
    _subscribe_worker(broker, settings, store, reader, stop, check_lease)
    await store.recover_interrupted()
    await broker.start()
    try:
        while not stop.is_set():
            await check_lease()
            await _set_worker_ready(broker, settings.ready_file)
            await _pause(stop, 3)
        await check_lease()
    finally:
        await broker.stop()


async def _set_worker_ready(broker: NatsBroker, path: Path | None) -> None:
    """
    Обнови отметку готовности при доступном брокере.

    Args:
        broker: клиент NATS.
        path: путь к файлу готовности или None.

    """
    if path and await broker.ping(timeout=1):
        path.touch()


def _subscribe_worker(
    broker: NatsBroker,
    settings: QueueSettings,
    store: JobRepository,
    reader: Reader,
    stop: asyncio.Event,
    check_lease: LeaseCheck,
) -> None:
    """
    Подпиши воркер на команды с ручным подтверждением.

    Args:
        broker: клиент NATS.
        settings: настройки потока и подписки.
        store: репозиторий заданий.
        reader: адаптер OCR.
        stop: сигнал остановки.
        check_lease: проверка блокировки воркера.

    """
    delivery_lock = asyncio.Lock()

    @broker.subscriber(
        settings.nats_subject,
        stream=JStream(settings.nats_stream, declare=False),
        durable=settings.nats_consumer,
        config=ConsumerConfig(ack_wait=65, max_ack_pending=1, max_deliver=-1),
        pull_sub=PullSub(batch_size=1, timeout=5.0),
        ack_policy=AckPolicy.MANUAL,
    )
    async def consume(msg: NatsMessage) -> None:
        """
        Обработай одну доставку из подписки.

        Args:
            msg: сообщение JetStream.

        """
        await _consume_message(
            msg,
            partial(_handle, store, reader, stop=stop, check_lease=check_lease),
            stop,
            delivery_lock,
        )


async def _consume_message(
    msg: NatsMessage,
    handle: Callable[[ReadCommand], Awaitable[bool]],
    stop: asyncio.Event,
    lock: asyncio.Lock,
) -> None:
    """
    Проверь команду и удерживай доставку во время обработки.

    Args:
        msg: сообщение JetStream.
        handle: обработчик проверенной команды.
        stop: сигнал остановки.
        lock: локальная блокировка последовательной обработки.

    """
    try:
        command = ReadCommand.model_validate_json(msg.body)
    except ValidationError:
        LOG.warning("worker.invalid_command")
        await msg.ack()
        return
    async with lock:
        heartbeat = asyncio.create_task(_keep_delivery(msg))
        try:
            await _settle_delivery(msg, partial(handle, command), stop)
        finally:
            heartbeat.cancel()
            await asyncio.gather(heartbeat, return_exceptions=True)


async def _settle_delivery(
    msg: NatsMessage, handle: Callable[[], Awaitable[bool]], stop: asyncio.Event
) -> None:
    """
    Подтверди доставку либо назначь повтор через три секунды.

    Args:
        msg: сообщение JetStream.
        handle: операция обработки команды.
        stop: сигнал остановки при потере блокировки.

    """
    try:
        await _reply_delivery(msg, await handle())
    except WorkerLeaseLostError:
        stop.set()
        await msg.nack(delay=3)
    except (StorageUnavailableError, NatsError) as error:
        LOG.warning("worker.command_deferred", error_type=type(error).__name__)
        await msg.nack(delay=3)


async def _reply_delivery(msg: NatsMessage, completed: bool) -> None:
    """
    Ответь брокеру после попытки обработки.

    Args:
        msg: сообщение JetStream.
        completed: признак, что доставку можно подтвердить.

    """
    if completed:
        await msg.ack()
    else:
        await msg.nack(delay=3)


def _register_stop_signals(stop: asyncio.Event) -> None:
    """
    Свяжи SIGINT и SIGTERM с остановкой фоновой роли.

    Args:
        stop: событие завершения процесса.

    """
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            signal.signal(sig, lambda *_: loop.call_soon_threadsafe(stop.set))


async def _main(role: str) -> None:
    """
    Запусти выбранную роль с настройками из окружения.

    Args:
        role: имя роли relay или worker.

    """
    stop = asyncio.Event()
    _register_stop_signals(stop)
    configure_logging()
    if role == "relay":
        await run_relay(QueueSettings(), stop)
    else:
        settings = WorkerSettings()
        key = settings.openai_api_key.get_secret_value()
        await run_worker(settings, stop, partial(luna_reader, key=key))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("relay", "worker"))
    asyncio.run(_main(parser.parse_args().role))
