"""
Загрузи настройки каждой роли из переменных окружения.

HTTP-роль знает хранилище, фоновые роли добавляют JetStream, ключ OpenAI требуется
обработчику.
"""

from pathlib import Path
from urllib.parse import urlsplit

from pydantic import (
    Field,
    PostgresDsn,
    SecretStr,
    TypeAdapter,
    ValidationError,
    field_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """
    Проверь подключение и пути HTTP-роли.

    Attributes:
        database_url: Адрес PostgreSQL с учётными данными роли.
        data_dir: Корень файлового хранилища.
        frontend_dir: Каталог собранного кабинета.

    """

    model_config = SettingsConfigDict(
        env_prefix="OCR_", env_ignore_empty=True, hide_input_in_errors=True
    )

    database_url: str = Field(repr=False, exclude=True)
    data_dir: Path = ROOT / "data-service"
    frontend_dir: Path = ROOT / "frontend" / "build"

    @field_validator("database_url")
    @classmethod
    def valid_postgres_url(cls, value: str) -> str:
        """
        Проверь протокол подключения к PostgreSQL.

        Args:
            value: адрес из переменной окружения.

        Returns:
            Проверенный адрес.

        Raises:
            ValueError: адрес отсутствует или использует неподдерживаемый протокол.

        """
        try:
            parsed = TypeAdapter(PostgresDsn).validate_python(value)
            if parsed.scheme in ("postgres", "postgresql", "postgresql+asyncpg"):
                return value
        except ValidationError:
            pass
        raise ValueError("Укажите OCR_DATABASE_URL с адресом PostgreSQL.")


class QueueSettings(Settings):
    """
    Настрой подключение фоновых ролей к JetStream.

    Attributes:
        nats_url: Адрес брокера.
        nats_stream: Поток заданий OCR.
        nats_subject: Тема команд распознавания.
        nats_consumer: Имя постоянной подписки обработчика.
        ready_file: Путь для отметки готовности процесса.

    """

    nats_url: str = Field(repr=False, exclude=True)
    nats_stream: str = "OCR_JOBS"
    nats_subject: str = "ocr.jobs.read"
    nats_consumer: str = "ocr-worker"
    ready_file: Path | None = None

    @field_validator("nats_url")
    @classmethod
    def valid_nats_url(cls, value: str) -> str:
        """
        Проверь адрес брокера перед запуском.

        Args:
            value: адрес из переменной окружения.

        Returns:
            Проверенный адрес NATS или TLS.

        Raises:
            ValueError: схема, хост или порт не проходят проверку.

        """
        try:
            parsed = urlsplit(value)
            if (
                parsed.scheme in ("nats", "tls")
                and parsed.hostname
                and parsed.port != 0
            ):
                return value
        except ValueError:
            pass
        raise ValueError("Укажите OCR_NATS_URL с адресом NATS.")


class WorkerSettings(QueueSettings):
    """
    Добавь ключ модели к настройкам фоновой обработки.

    Attributes:
        openai_api_key: Секрет для запросов OpenAI, скрытый в выводе настроек.

    """

    openai_api_key: SecretStr = Field(
        validation_alias="OPENAI_API_KEY", repr=False, exclude=True
    )

    @field_validator("openai_api_key")
    @classmethod
    def valid_openai_key(cls, value: SecretStr) -> SecretStr:
        """
        Удали внешние пробелы и проверь наличие ключа.

        Args:
            value: секрет из окружения воркера.

        Returns:
            Непустой секрет.

        Raises:
            ValueError: ключ состоит только из пробелов или пуст.

        """
        key = value.get_secret_value().strip()
        if not key:
            raise ValueError("Укажите OPENAI_API_KEY для обработчика.")
        return SecretStr(key)
