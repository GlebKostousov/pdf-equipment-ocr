"""
Управляй подключениями и транзакциями PostgreSQL.

Репозитории одной роли используют общий пул. Запись нескольких связанных изменений
выполняется в одной транзакции.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from socket import gaierror

from asyncpg import PostgresError
from sqlalchemy import URL, make_url, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ocr_web.errors import StorageUnavailableError


def postgres_url(database_url: str) -> URL:
    """
    Подготовь адрес PostgreSQL для асинхронного драйвера.

    Args:
        database_url: адрес подключения из настроек.

    Returns:
        Адрес с драйвером asyncpg.

    Raises:
        ValueError: адрес использует неподдерживаемый драйвер.

    """
    url = make_url(database_url)
    if url.drivername in ("postgres", "postgresql", "postgresql+asyncpg"):
        return url.set(drivername="postgresql+asyncpg")
    raise ValueError("Для OCR требуется PostgreSQL через asyncpg.")


class PostgresDatabase:
    """
    Предоставь репозиториям сессии из общего пула.

    Attributes:
        root: Корень файлового хранилища документов.

    """

    def __init__(self, database_url: str, root: Path) -> None:
        """
        Открой фабрику сессий для одной роли процесса.

        Args:
            database_url: адрес подключения PostgreSQL.
            root: корень хранения сканов и PDF.

        """
        self.root = root
        self._engine = create_async_engine(
            postgres_url(database_url), hide_parameters=True, pool_pre_ping=True
        )
        self._sessions = async_sessionmaker(self._engine, expire_on_commit=False)

    async def close(self) -> None:
        """Освободи соединения в пуле."""
        await self._engine.dispose()

    async def health(self) -> None:
        """
        Проверь, что PostgreSQL отвечает на запрос.

        Raises:
            StorageUnavailableError: проверочный запрос завершился сбоем.

        """
        async with self.session() as session:
            await session.execute(text("SELECT 1"))

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        """
        Открой сессию с фиксацией при успехе и откатом при исключении.

        Отдельный контекст сессии закрывает её и при сбое фиксации.

        Yields:
            Сессия на время одной операции.

        Raises:
            StorageUnavailableError: сессия или фиксация оборвалась из-за сбоя БД.

        """
        async with self.session() as session, session.begin():
            yield session

    def directory(self, document_id: str) -> Path:
        """
        Построй путь к файлам документа.

        Args:
            document_id: идентификатор документа.

        Returns:
            Каталог для исходника и сканов.

        """
        return self.root / "documents" / document_id

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """
        Создай сессию для чтения.

        Yields:
            Сессия до выхода из контекста.

        Raises:
            StorageUnavailableError: драйвер или PostgreSQL отказал в операции.

        """
        try:
            async with self._sessions() as session:
                yield session
        except (SQLAlchemyError, PostgresError, ConnectionError, gaierror) as error:
            raise StorageUnavailableError(
                f"Ошибка PostgreSQL: {type(error).__name__}."
            ) from error

    @property
    def url(self) -> URL:
        """
        Верни адрес для отдельного подключения воркера.

        Returns:
            Адрес асинхронного подключения.

        """
        return self._engine.url
