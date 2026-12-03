"""
Подготовь профили pytest и изоляцию подключений.

Фикстуры запрещают доступ к хранилищу в юнит-тестах и выдают отдельную PostgreSQL
сценарию, которому нужна база.
"""

import asyncio
import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Never
from uuid import uuid4

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

TEST_ROOT = Path(__file__).resolve().parent
ROOT = TEST_ROOT.parent
LEVEL_BY_FOLDER = {"unit": "no_db", "integration": "db", "system": "isolated_db"}
MARKERS = {
    "unit": "чистая логика",
    "integration": "совместная работа сервиса, хранилища и очереди",
    "system": "восстановление процесса и изменения схемы",
    "api": "HTTP-контракт",
    "no_db": "без соединений с базой",
    "db": "проверка с реальной базой данных",
    "isolated_db": "отдельная база для миграции или перезапуска",
}


def pytest_configure(config: pytest.Config) -> None:
    """
    Зарегистрируй метки профилей и HTTP-контракта.

    Args:
        config: конфигурация текущей сессии pytest.

    """
    for name, description in MARKERS.items():
        config.addinivalue_line("markers", f"{name}: {description}")


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """
    Проставь уровни изоляции собранным тестам.

    Args:
        items: тесты, найденные pytest.

    """
    for item in items:
        _mark_test_profile(item)


def _mark_test_profile(item: pytest.Item) -> None:
    """
    Назначь профиль по каталогу и отметь проверки HTTP.

    Args:
        item: собранный сценарий.

    Raises:
        pytest.UsageError: каталог неизвестен или явный профиль конфликтует с каталогом.

    """
    folder = item.path.relative_to(TEST_ROOT).parts[0]
    level = _database_level(item, folder)
    item.add_marker(folder)
    item.add_marker(level)
    if folder == "integration" and item.path.stem.endswith("_web"):
        item.add_marker("api")


def _database_level(item: pytest.Item, folder: str) -> str:
    """
    Определи уровень доступа к базе для сценария.

    Args:
        item: собранный сценарий.
        folder: каталог с тестом.

    Returns:
        Обязательная подпись профиля базы.

    Raises:
        pytest.UsageError: профиль отсутствует или конфликтует с меткой сценария.

    """
    level = LEVEL_BY_FOLDER.get(folder)
    if level is None:
        raise pytest.UsageError(f"Для {item.nodeid} не задан тестовый профиль")
    if any(
        mark.name in LEVEL_BY_FOLDER.values() and mark.name != level
        for mark in item.iter_markers()
    ):
        raise pytest.UsageError(f"У {item.nodeid} конфликт уровней базы")
    return level


@pytest.fixture(autouse=True)
def guard_no_db(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Запрети подключения в сценариях без базы.

    Args:
        request: контекст теста с маркерами.
        monkeypatch: фикстура временной подмены соединений.

    """
    if request.node.get_closest_marker("no_db") is None:
        return

    def blocked_connect(*_args: object, **_kwargs: object) -> Never:
        """
        Останови тест при попытке открыть базу.

        Args:
            *_args: позиционные аргументы подключения.
            **_kwargs: именованные аргументы подключения.

        Raises:
            pytest.fail.Exception: сценарий с профилем no_db обратился к базе.

        """
        pytest.fail("Тест с меткой no_db открыл соединение с базой")

    monkeypatch.setattr(sqlite3, "connect", blocked_connect)
    monkeypatch.setattr(asyncpg, "connect", blocked_connect)
    monkeypatch.setattr(asyncpg, "create_pool", blocked_connect)


async def _change_database(url: str, statement: str) -> None:
    """
    Выполни команду создания или удаления тестовой базы.

    Args:
        url: адрес административного подключения тестового PostgreSQL.
        statement: операция над отдельной базой.

    """
    connection = await asyncpg.connect(url, timeout=5)
    try:
        await connection.execute(statement)
    finally:
        await connection.close()


@pytest.fixture
def test_database_url() -> Iterator[str]:
    """
    Создай отдельную базу на время сценария и удали после него.

    Yields:
        Адрес PostgreSQL для изолированных транзакций теста.

    """
    configured = os.environ.get("OCR_TEST_DATABASE_URL")
    if not configured:
        pytest.fail("Задайте OCR_TEST_DATABASE_URL для отдельного тестового PostgreSQL")
    url = make_url(configured)
    if url.drivername != "postgresql+asyncpg":
        pytest.fail("OCR_TEST_DATABASE_URL должен начинаться с postgresql+asyncpg://")
    admin = url.set(drivername="postgresql").render_as_string(hide_password=False)
    database = f"ocr_test_{uuid4().hex}"
    asyncio.run(
        _change_database(admin, f'CREATE DATABASE "{database}" TEMPLATE template0')
    )
    try:
        yield url.set(database=database).render_as_string(hide_password=False)
    finally:
        asyncio.run(_change_database(admin, f'DROP DATABASE "{database}" WITH (FORCE)'))


@pytest.fixture
def migrate(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Config:
    """
    Направь Alembic в созданную для сценария базу.

    Args:
        test_database_url: адрес отдельной базы.
        monkeypatch: фикстура временного изменения окружения.

    Returns:
        Конфигурация Alembic из проекта.

    """
    monkeypatch.setenv("OCR_DATABASE_URL", test_database_url)
    return Config(str(ROOT / "alembic.ini"))


@pytest.fixture
def migrated_database_url(migrate: Config, test_database_url: str) -> str:
    """
    Накати миграции перед использованием тестового хранилища.

    Args:
        migrate: конфигурация Alembic.
        test_database_url: адрес отдельной базы.

    Returns:
        Адрес базы со схемой текущей версии.

    """
    command.upgrade(migrate, "head")
    return test_database_url
