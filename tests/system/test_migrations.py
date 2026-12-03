"""
Проверь чистую установку схемы OCR.

Системный сценарий применяет миграции к отдельной PostgreSQL и читает фактические
таблицы и ограничения.
"""

import asyncio

import asyncpg
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.engine import make_url


def test_upgrade_builds_current_schema_and_keeps_unique_operations(
    migrate: Config, test_database_url: str
) -> None:
    """
    Проверь актуальную схему и ограничения, защищающие от повторных операций.

    Args:
        migrate: конфигурация Alembic.
        test_database_url: адрес базы, выделенной сценарию.

    """
    command.upgrade(migrate, "head")
    command.upgrade(migrate, "head")
    head = ScriptDirectory.from_config(migrate).get_current_head()
    url = make_url(test_database_url).set(drivername="postgresql")

    async def read_schema() -> tuple[str, set[str], set[tuple[str, tuple[str, ...]]]]:
        """
        Прочитай ревизию, таблицы и уникальные ограничения.

        Returns:
            Ревизия миграции и два набора свойств установленной схемы.

        """
        conn = await asyncpg.connect(url.render_as_string(hide_password=False))
        try:
            revision = await conn.fetchval("SELECT version_num FROM alembic_version")
            tables = await conn.fetch(
                "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()"
            )
            unique_keys = await conn.fetch(
                """
                SELECT rel.relname, array_agg(col.attname ORDER BY key.position) AS columns
                  FROM pg_constraint con
                  JOIN pg_class rel ON rel.oid = con.conrelid
                  JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
                  CROSS JOIN LATERAL
                    unnest(con.conkey) WITH ORDINALITY AS key(number, position)
                  JOIN pg_attribute col ON col.attrelid = rel.oid AND col.attnum = key.number
                 WHERE nsp.nspname = current_schema() AND con.contype IN ('u', 'p')
                 GROUP BY rel.relname, con.oid
                """
            )
            return (
                revision,
                {row["tablename"] for row in tables},
                {(row["relname"], tuple(row["columns"])) for row in unique_keys},
            )
        finally:
            await conn.close()

    revision, tables, unique_keys = asyncio.run(read_schema())
    assert revision == head
    assert {
        "documents",
        "pages",
        "ocr_outbox",
        "exports",
        "review_audit",
        "review_drafts",
    } <= tables
    assert {
        ("documents", ("sha256",)),
        ("ocr_outbox", ("document_id", "generation")),
        ("exports", ("document_id", "revision")),
    } <= unique_keys
