"""
Запусти локальные проверки сервера и кабинета OCR.

Сценарий объединяет те же команды, которые вызывают pre-commit и CI.
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUFF_TARGETS = (
    "ocr_web",
    "migrations",
    "tests",
    "scripts",
    "ocr_primitives.py",
    "luna_ocr.py",
    "equipment_fields.py",
)


def main() -> int:
    """
    Собери и выполни проверки по переданным флагам.

    Returns:
        Первый ненулевой код проверки или 0.

    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tests", action="store_true", help="Также выполнить все профили pytest"
    )
    parser.add_argument(
        "--frontend", action="store_true", help="Также проверить кабинет OCR"
    )
    args = parser.parse_args()
    checks = [
        ("-m", "ruff", "format", "--check", *RUFF_TARGETS),
        ("-m", "ruff", "check", *RUFF_TARGETS),
        ("-m", "mypy", "--strict", "ocr_web", "ocr_primitives.py"),
        (
            "-c",
            "from importlinter.cli import lint_imports_command; lint_imports_command()",
            "--no-cache",
            "--no-logo",
        ),
        ("-m", "scripts.check_architecture"),
    ]
    if args.tests:
        checks.append(("-m", "pytest", "-q", "tests"))
    commands = [(sys.executable, *check) for check in checks]
    if args.frontend:
        commands.extend(_frontend_commands(parser))
    return _run_checks(commands)


def _frontend_commands(parser: argparse.ArgumentParser) -> list[tuple[str, ...]]:
    """
    Собери команды проверок кабинета.

    Args:
        parser: разборщик аргументов для сообщения о недоступном pnpm.

    Returns:
        Команды линтинга, типов, OpenAPI и тестов.

    Raises:
        SystemExit: pnpm отсутствует в PATH.

    """
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        parser.error("Для --frontend нужен pnpm из frontend/package.json")
    return [
        (pnpm, "-C", "frontend", "run", task)
        for task in ("lint", "check", "check:api", "test")
    ]


def _run_checks(commands: list[tuple[str, ...]]) -> int:
    """
    Выполни команды из корня проекта и выведи их коды завершения.

    Args:
        commands: команды проверок в порядке запуска.

    Returns:
        Первый ненулевой код или 0.

    """
    exit_code = 0
    for command in commands:
        print(f"> {subprocess.list2cmdline(command)}", flush=True)
        result = subprocess.run(command, cwd=ROOT, check=False)
        print(f"Код завершения {result.returncode}", flush=True)
        exit_code = exit_code or result.returncode
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
