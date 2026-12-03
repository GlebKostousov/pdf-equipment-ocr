"""
Дай ролям OCR доступ к PostgreSQL.

Репозитории разделены по работе с исходниками, заданиями, публикацией и операторской
проверкой. HTTP-сервер, обработчик и relay используют этот фасад и открывают подключения
через PostgresDatabase.
"""

from ._documents import DocumentRepository
from ._jobs import JobRepository, LeaseCheck
from ._outbox import OutboxRepository
from ._reviews import ReviewRepository
from .database import PostgresDatabase

__all__ = [
    "DocumentRepository",
    "JobRepository",
    "LeaseCheck",
    "OutboxRepository",
    "PostgresDatabase",
    "ReviewRepository",
]
