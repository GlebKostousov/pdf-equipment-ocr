"""
Выгрузи OpenAPI для генератора типов кабинета.

Сценарий строит схему HTTP-роли без запуска сервера и подключения к PostgreSQL.
"""

import argparse
import json
import sys
from pathlib import Path

from ocr_web._settings import Settings
from ocr_web.service import create_app


def main() -> None:
    """Выведи схему OpenAPI в стандартный вывод для генератора типов."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path)
    path = parser.parse_args().output
    app = create_app(Settings(database_url="postgresql://schema@localhost/schema"))
    data = (
        json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
    if path:
        path.write_text(data, encoding="utf-8")
    else:
        sys.stdout.buffer.write(data.encode())


if __name__ == "__main__":
    main()
