"""
Примени правила операторской проверки к позициям листа.

Сценарий сверяет идентификаторы, сохраняет происхождение находок и возвращает состояние
для репозитория.
"""

from .contracts import Item, PageReview
from .errors import (
    DuplicateItemError,
    WrongPageError,
)


def review_page_items(
    number: int,
    change: PageReview,
    current: list[Item],
    observed: list[Item],
    other_ids: set[str],
) -> tuple[list[Item], bool]:
    """
    Проверь правки листа и реши, можно ли подтвердить сохранённое состояние.

    Args:
        number: номер листа.
        change: команда оператора с позициями и флагом подтверждения.
        current: текущие рабочие позиции.
        observed: исходные находки Luna.
        other_ids: идентификаторы позиций на других листах.

    Returns:
        Позиции к сохранению и итоговый признак подтверждения.

    Raises:
        OcrError: указаны чужой лист или повторный идентификатор.

    """
    _validate_item_ids(number, change.items, other_ids)
    items = _resolve_items(current, observed, change.items)
    return items, change.checked and items == current


def _validate_item_ids(number: int, items: list[Item], other_ids: set[str]) -> None:
    """
    Проверь принадлежность позиций листу и уникальность идентификаторов.

    Args:
        number: номер листа.
        items: позиции из команды оператора.
        other_ids: идентификаторы на соседних листах.

    Raises:
        OcrError: позиция принадлежит другому листу или идентификатор повторяется.

    """
    if any(item.page != number for item in items):
        raise WrongPageError()
    ids = {item.id for item in items}
    if len(ids) != len(items) or ids & other_ids:
        raise DuplicateItemError()


def _resolve_items(
    current: list[Item], source: list[Item], proposed: list[Item]
) -> list[Item]:
    """
    Восстанови происхождение и исходные значения позиций.

    Args:
        current: текущее рабочее состояние.
        source: исходные находки по идентификаторам.
        proposed: позиции из формы.

    Returns:
        Позиции с вычисленным происхождением и признаком правки.

    """
    existing = {item.id: item for item in current}
    observed = {item.id: item for item in source}
    audited = []
    metadata = {"origin", "edited", "quantity_raw"}
    for item in proposed:
        original = observed.get(item.id)
        reference = original or existing.get(item.id)
        origin = reference.origin if reference else "operator"
        edited = bool(
            origin == "luna"
            and reference
            and (
                item.model_dump(exclude=metadata)
                != reference.model_dump(exclude=metadata)
                or (original is None and reference.edited)
            )
        )
        audited.append(
            item.model_copy(
                update={
                    "origin": origin,
                    "edited": edited,
                    "quantity_raw": reference.quantity_raw
                    if reference
                    else item.quantity_raw,
                }
            )
        )
    return audited
