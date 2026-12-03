"""
Проверь границы рабочего кода и тестов.

Проверка читает AST Python, запрещает зависимости тестов без базы от хранилища и
ограничивает вложенность циклов.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_TOOLS = ("ocr_primitives.py", "luna_ocr.py", "equipment_fields.py")
DB_MODULES = (
    "sqlite3",
    "_sqlite3",
    "asyncpg",
    "ocr_web.postgres",
    "ocr_web._routes",
    "ocr_web.service",
    "ocr_web.runtime",
)


def _read_tree(path: Path) -> ast.AST:
    """
    Разбери исходник Python для статической проверки.

    Args:
        path: путь к проверяемому файлу.

    Returns:
        Синтаксическое дерево исходника.

    """
    return ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))


def imports(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """
    Перечисли импорты и позиции в исходнике.

    Args:
        tree: синтаксическое дерево модуля.

    Yields:
        Номер строки и имя импортируемого модуля.

    """
    for node in ast.walk(tree):
        yield from _node_imports(node)


def _node_imports(node: ast.AST) -> Iterator[tuple[int, str]]:
    """
    Извлеки импорты из одного узла дерева.

    Args:
        node: проверяемый узел AST.

    Yields:
        Номер строки и имя модуля для каждого импорта в узле.

    """
    if isinstance(node, ast.Import):
        yield from ((node.lineno, name.name) for name in node.names)
    if isinstance(node, ast.ImportFrom):
        yield from ((node.lineno, name) for name in _imported_modules(node))


def _imported_modules(node: ast.ImportFrom) -> Iterator[str]:
    """
    Разверни форму from import до проверяемых имён.

    Args:
        node: узел импорта из модуля.

    Yields:
        Зависимости, учитываемые проверкой границ.

    """
    if node.module not in (None, "ocr_web"):
        yield node.module
        return
    prefix = "ocr_web." if node.module else ""
    yield from (f"{prefix}{name.name}" for name in node.names)


def runtime_violations(path: Path) -> Iterator[str]:
    """
    Найди зависимости рабочего исходника от тестов и экспериментов.

    Args:
        path: путь к исходнику рабочего слоя.

    Yields:
        Нарушения с путём и номером строки.

    """
    relative = path.relative_to(ROOT).as_posix()
    for line, module in imports(_read_tree(path)):
        problem = _runtime_import_problem(module)
        if problem:
            yield f"{relative}:{line}: {problem}"


def _runtime_import_problem(module: str) -> str | None:
    """
    Проверь допустимость импорта из рабочего слоя.

    Args:
        module: имя импортируемого модуля.

    Returns:
        Причина запрета либо None.

    """
    if module == "ocr" or any(
        part.startswith("benchmark") for part in module.split(".")
    ):
        return f"рабочий код импортирует эксперимент {module}"
    if module == "tests" or module.startswith("tests."):
        return "рабочий код импортирует тесты"
    return None


def _unit_test_violations(path: Path) -> Iterator[str]:
    """
    Найди прямые импорты инфраструктуры в тестах без базы.

    Args:
        path: путь к тестовому исходнику.

    Yields:
        Нарушения с путём и номером строки.

    """
    for line, module in imports(_read_tree(path)):
        if any(module == db or module.startswith(f"{db}.") for db in DB_MODULES):
            yield (
                f"{path.relative_to(ROOT).as_posix()}:{line}: "
                f"юнит-тест импортирует зависимость от БД {module}"
            )


def _loop_depth(node: ast.AST, depth: int) -> int:
    """
    Посчитай глубину циклов в текущей области кода.

    Args:
        node: узел синтаксического дерева.
        depth: глубина родительского узла.

    Returns:
        Глубина с учётом границы функции или класса.

    """
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return 0
    return depth + int(isinstance(node, (ast.For, ast.AsyncFor)))


def _nested_loops(node: ast.AST, depth: int = 0) -> Iterator[int]:
    """
    Найди циклы глубже второго уровня.

    Args:
        node: проверяемый узел AST.
        depth: глубина родительского узла.

    Yields:
        Номера строк с превышением вложенности.

    """
    depth = _loop_depth(node, depth)
    if depth > 2 and isinstance(node, (ast.For, ast.AsyncFor)):
        yield node.lineno
    for child in ast.iter_child_nodes(node):
        yield from _nested_loops(child, depth)


def _loop_violations(paths: list[Path]) -> Iterator[str]:
    """
    Подготовь диагностику вложенности для списка файлов.

    Args:
        paths: исходники для проверки.

    Yields:
        Нарушения CG001 с путём и номером строки.

    """
    for path in paths:
        relative = path.relative_to(ROOT).as_posix()
        yield from (
            f"{relative}:{line}: CG001 вложенность for и async for больше двух"
            for line in _nested_loops(_read_tree(path))
        )


def main() -> int:
    """
    Проверь правила импорта и вложенности по исходникам проекта.

    Returns:
        Код 0 при успехе и 1 при нарушениях.

    """
    sources = [*sorted((ROOT / "ocr_web").rglob("*.py"))]
    sources.extend(ROOT / name for name in RUNTIME_TOOLS)
    problems = [problem for path in sources for problem in runtime_violations(path)]
    problems.extend(
        problem
        for path in sorted((ROOT / "tests" / "unit").rglob("*.py"))
        for problem in _unit_test_violations(path)
    )
    problems.extend(
        _loop_violations(
            [
                *sources,
                *sorted((ROOT / "tests").rglob("*.py")),
                *sorted((ROOT / "scripts").rglob("*.py")),
            ]
        )
    )
    if problems:
        print("\n".join(problems))
        return 1
    print("Изоляция модулей, юнит-тестов и вложенность циклов проверены")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
