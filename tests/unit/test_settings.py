"""
Проверь настройки ролей без серверов и локальных файлов.

Юнит-тесты меняют окружение и проверяют требования к PostgreSQL и ключу модели.
"""

import pytest
from pydantic import ValidationError

from ocr_web._settings import QueueSettings, Settings, WorkerSettings


def test_database_address_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Проверь, что без адреса PostgreSQL настройки не создаются.

    Args:
        monkeypatch: фикстура временного изменения окружения.

    """
    monkeypatch.delenv("OCR_DATABASE_URL", raising=False)
    with pytest.raises(ValidationError, match="database_url"):
        Settings()


@pytest.mark.parametrize("value", ["sqlite:///sample.db", "broken:fake-password"])
def test_database_address_rejects_non_postgres(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    """
    Проверь отказ для неподдерживаемой строки подключения.

    Args:
        monkeypatch: фикстура временного изменения окружения.
        value: адрес, который нужно отклонить.

    """
    monkeypatch.setenv("OCR_DATABASE_URL", value)
    with pytest.raises(ValidationError, match="Укажите OCR_DATABASE_URL") as caught:
        Settings()
    assert value not in str(caught.value)


def test_worker_key_is_separate_from_api_and_relay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Проверь, что API и relay запускаются без ключа модели.

    Args:
        monkeypatch: фикстура временного изменения окружения.

    """
    monkeypatch.setenv("OCR_DATABASE_URL", "postgresql://test:db-marker@localhost/ocr")
    monkeypatch.setenv("OCR_NATS_URL", "nats://test:queue-marker@localhost:4222")
    monkeypatch.setenv("OPENAI_API_KEY", "worker-marker")
    worker = WorkerSettings()
    assert worker.openai_api_key.get_secret_value() == "worker-marker"
    for settings in (Settings(), QueueSettings(), worker):
        output = f"{settings!r} {settings.model_dump()}"
        assert "db-marker" not in output
        assert "queue-marker" not in output
        assert "worker-marker" not in output
    assert not hasattr(Settings(), "openai_api_key")
    assert not hasattr(QueueSettings(), "openai_api_key")


def test_worker_requires_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Проверь отказ обработчика при отсутствии ключа.

    Args:
        monkeypatch: фикстура временного изменения окружения.

    """
    monkeypatch.setenv("OCR_DATABASE_URL", "postgresql://test@localhost/ocr")
    monkeypatch.setenv("OCR_NATS_URL", "nats://localhost:4222")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        WorkerSettings()
