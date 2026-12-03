"""
Настрой структурированные журналы процессов OCR.

HTTP-роль, relay и обработчик используют общий формат.
"""

import structlog
from structlog.contextvars import merge_contextvars


def configure_logging() -> None:
    """Настрой обработчики структурированных событий процесса."""
    structlog.configure(
        processors=[
            merge_contextvars,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ]
    )
