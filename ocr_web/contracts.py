"""
Опиши входные данные, состояния и формат утверждённой выгрузки.

HTTP и хранение используют общие модели для проверки правок и формирования JSON.
"""

import re
from collections.abc import Mapping
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from equipment_fields import ATTRIBUTES, BASE_FIELDS, MISSING, SOURCE_FIELDS

DocumentStatus = Literal["queued", "processing", "failed", "review", "ready"]
type DocumentAction = Literal["retry", "review", "verify_remaining", "download"]
DOCUMENT_ACTIONS: dict[DocumentStatus, tuple[DocumentAction, ...]] = {
    "failed": ("retry",),
    "ready": ("review", "download"),
    "review": ("review", "verify_remaining"),
}
PageStatus = Literal["pending", "completed", "error"]
Value = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9-]{1,64}$")]
Coordinate = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)] | None


def _check_boundaries(start: float | None, end: float | None) -> None:
    """
    Проверь, что пара координат задана целиком и в правильном порядке.

    Args:
        start: нижняя граница диапазона.
        end: верхняя граница диапазона.

    Raises:
        ValueError: задана одна граница либо нижняя не меньше верхней.

    """
    if (start is None) != (end is None) or (
        start is not None and end is not None and start >= end
    ):
        raise ValueError("Укажите обе границы в правильном порядке")


class Item(BaseModel):
    """
    Опиши позицию оборудования и её связь со сканом.

    Attributes:
        id: Идентификатор позиции в документе.
        page: Номер физического листа с единицы.
        position: Обозначение в таблице.
        name: Наименование оборудования из документа.
        quantity: Число из колонки количества.
        quantity_raw: Исходное количество с отметкой о примечании.
        unit: Единица измерения количества.
        equipment_type: Тип оборудования.
        manufacturer_model: Производитель или модель.
        volume: Объём.
        connection_type: Тип соединения.
        flow_capacity: Пропускная способность.
        flow_rate: Расход.
        max_temperature: Предельная температура.
        max_pressure: Предельное давление.
        diameter: Диаметр.
        material: Материал.
        accuracy_class: Класс точности.
        protection_class: Класс защиты.
        other_characteristics: Характеристики, которым нет отдельного поля.
        source_y: Вертикальная точка привязки в процентах от высоты.
        source_start_y: Верхняя граница в процентах от высоты.
        source_end_y: Нижняя граница в процентах от высоты.
        source_left_x: Левая граница в процентах от ширины.
        source_right_x: Правая граница в процентах от ширины.
        from_previous: Позиция продолжается с предыдущего листа.
        to_next: Позиция продолжается на следующем листе.
        origin: Источник позиции: Luna или оператор.
        edited: Оператор изменил находку Luna.

    """

    model_config = ConfigDict(extra="forbid")

    id: Identifier
    page: int = Field(ge=1)
    position: Value = MISSING
    name: Value
    quantity: Value
    quantity_raw: Value | None = None
    unit: Value = MISSING
    equipment_type: Value = MISSING
    manufacturer_model: Value = MISSING
    volume: Value = MISSING
    connection_type: Value = MISSING
    flow_capacity: Value = MISSING
    flow_rate: Value = MISSING
    max_temperature: Value = MISSING
    max_pressure: Value = MISSING
    diameter: Value = MISSING
    material: Value = MISSING
    accuracy_class: Value = MISSING
    protection_class: Value = MISSING
    other_characteristics: Value = MISSING
    source_y: Coordinate = None
    source_start_y: Coordinate = None
    source_end_y: Coordinate = None
    source_left_x: Coordinate = None
    source_right_x: Coordinate = None
    from_previous: bool = False
    to_next: bool = False
    origin: Literal["luna", "operator"] = "luna"
    edited: bool = False

    @model_validator(mode="before")
    @classmethod
    def split_quantity_footnote(cls, data: object) -> object:
        """
        Отдели звёздочку примечания от числового значения.

        Args:
            data: входные данные позиции до проверки модели.

        Returns:
            Исходный объект либо копия с числом и печатным значением.

        """
        if isinstance(data, dict) and isinstance(data.get("quantity"), str):
            quantity = data["quantity"].strip()
            marked = re.fullmatch(
                r"([0-9]{1,18}(?:[.,][0-9]{1,9})?)\s*\*{1,3}", quantity
            )
            if marked:
                return {**data, "quantity": marked[1], "quantity_raw": quantity}
        return data

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """
        Отклони отсутствующее наименование оборудования.

        Args:
            value: проверяемое название.

        Returns:
            Заполненное наименование.

        Raises:
            ValueError: название пустое или содержит только прочерк.

        """
        if value in ("", "-", MISSING):
            raise ValueError("Укажите название оборудования")
        return value

    @field_validator("quantity")
    @classmethod
    def validate_quantity(cls, value: str) -> str:
        """
        Проверь, что количество записано числом.

        Args:
            value: значение из колонки количества.

        Returns:
            Строка с целым или дробным количеством.

        Raises:
            ValueError: запись не соответствует формату числа.

        """
        if not re.fullmatch(r"[0-9]{1,18}(?:[.,][0-9]{1,9})?", value):
            raise ValueError("Укажите число из графы количества")
        return value

    def check_geometry(self) -> None:
        """
        Проверь границы подсветки и допустимость точки привязки.

        Raises:
            ValueError: границы неполные, перепутаны либо точка выходит за вертикальный
                диапазон.

        """
        _check_boundaries(self.source_left_x, self.source_right_x)
        _check_boundaries(self.source_start_y, self.source_end_y)
        if (
            self.source_start_y is not None
            and self.source_end_y is not None
            and (
                self.source_y is None
                or not self.source_start_y <= self.source_y <= self.source_end_y
            )
        ):
            raise ValueError("Центр привязки должен находиться внутри строки")


class ReviewRevision(BaseModel):
    """
    Привяжи команду к версии, которую видел оператор.

    Attributes:
        revision: Ожидаемая рабочая ревизия документа.

    """

    model_config = ConfigDict(extra="forbid")

    revision: int = Field(ge=0)


class PageReview(ReviewRevision):
    """
    Прими позиции листа и решение о подтверждении.

    Attributes:
        checked: Оператор подтверждает сохранённое состояние.
        items: Полный рабочий список позиций листа.
        draft_token: Токен черновика, из которого сохранена форма.

    """

    checked: bool
    items: list[Item] = Field(max_length=400)
    draft_token: Identifier | None = Field(
        None, description="Версия сохранённого черновика формы"
    )

    @field_validator("items")
    @classmethod
    def validate_source(cls, items: list[Item]) -> list[Item]:
        """
        Проверь привязки всех присланных позиций.

        Args:
            items: рабочий список позиций.

        Returns:
            Список с проверенными привязками.

        Raises:
            ValueError: одна из привязок нарушает границы подсветки.

        """
        for item in items:
            item.check_geometry()
        return items


class Page(BaseModel):
    """
    Передай рабочее состояние одного листа в кабинет.

    Attributes:
        page: Номер физического листа.
        status: Статус распознавания.
        checked: Отметка оператора.
        items: Список позиций после правок.
        rejected: Число отклонённых строк модели.
        observed_items: Первоначальные принятые находки Luna. None означает отсутствие
            снимка.

    """

    page: int
    status: PageStatus
    checked: bool
    items: list[Item]
    rejected: int
    observed_items: list[Item] | None = Field(
        None,
        description="Исходные допущенные находки Luna. Null — снимок не сохранился, пустой список — находок не было.",
    )


class Document(BaseModel):
    """
    Передай состояние документа и доступные действия в кабинет.

    Attributes:
        id: Идентификатор документа.
        source: Имя исходного PDF.
        sha256: Хеш исходного файла.
        status: Текущий этап обработки.
        revision: Рабочая версия для контроля конкурентных правок.
        total: Число физических листов.
        completed: Число успешно распознанных листов.
        checked: Число подтверждённых листов.
        error: Сообщение о сбое, если обработка остановилась.
        actions: Действия, доступные в текущем состоянии.

    """

    id: str
    source: str
    sha256: str = Field(description="Хеш SHA‑256 исходного PDF")
    status: DocumentStatus = Field(description="Текущий этап обработки документа")
    revision: int = Field(
        description="Версия рабочего результата для защиты от устаревших правок"
    )
    total: int = Field(description="Число физических листов PDF")
    completed: int = Field(description="Число листов с завершённым распознаванием")
    checked: int = Field(description="Число подтверждённых оператором листов")
    error: str | None = Field(
        description="Причина сбоя и следующее действие, если обработка остановилась"
    )

    actions: list[Literal["retry", "review", "verify_remaining", "download"]] = Field(
        default_factory=list,
        description="Разрешённые действия для текущего состояния документа",
    )

    @model_validator(mode="after")
    def set_actions(self) -> "Document":
        """
        Вычисли доступные операции по состоянию документа.

        Returns:
            Сводка с заполненным списком действий.

        """
        self.actions = list(DOCUMENT_ACTIONS.get(self.status, ()))
        return self


class FormDraft(ReviewRevision):
    """
    Сохрани незавершённую форму для восстановления в кабинете.

    Attributes:
        page: Лист редактируемой позиции.
        item_id: Идентификатор позиции, включая ещё не добавленную.
        new_item: Форма относится к новой позиции.
        values: Введённые оператором значения.
        marker: Вертикальная точка привязки в процентах.
        manual_x: Горизонтальная точка ручной привязки в процентах.
        draft_token: Токен сохранённой формы для следующей операции.

    """

    page: int = Field(ge=1)
    item_id: Identifier
    new_item: bool
    values: dict[str, Value] = Field(max_length=len(ATTRIBUTES) + len(BASE_FIELDS))
    marker: Coordinate = None
    manual_x: Coordinate = None
    draft_token: Identifier | None = Field(
        None, description="Токен прежней версии черновика при сохранении"
    )

    @field_validator("values")
    @classmethod
    def known_fields(cls, values: dict[str, str]) -> dict[str, str]:
        """
        Проверь имена полей формы по словарю оборудования.

        Args:
            values: значения из формы оператора.

        Returns:
            Словарь с разрешёнными полями.

        Raises:
            ValueError: форма содержит неизвестное поле.

        """
        if values.keys() - {*ATTRIBUTES, *BASE_FIELDS}:
            raise ValueError("Неизвестное поле позиции")
        return values


class ReviewSnapshot(BaseModel):
    """
    Передай данные экрана проверки одним ответом.

    Attributes:
        document: Состояние и ревизия документа.
        pages: Рабочие листы по порядку PDF.
        attributes: Русские подписи характеристик.
        draft: Последняя сохранённая форма при наличии.

    """

    document: Document
    pages: list[Page]
    attributes: dict[str, str]
    draft: FormDraft | None


class BulkReviewPreview(ReviewRevision):
    """
    Покажи состав массового подтверждения на одной ревизии.

    Attributes:
        pages: Номера оставшихся листов.
        unavailable_pages: Номера оставшихся листов без JPEG.

    """

    pages: list[int]
    unavailable_pages: list[int]


class AuditEntry(BaseModel):
    """
    Передай запись журнала работы над документом.

    Attributes:
        actor: Роль, выполнившая действие.
        action: Машинное имя действия.
        revision: Ревизия, к которой относится событие.
        page: Затронутый лист, если указан.
        at: Время записи события.

    """

    actor: str
    action: str
    revision: int
    page: int | None
    at: datetime


class ErrorResponse(BaseModel):
    """
    Передай отказ операции в читаемом и машинном виде.

    Attributes:
        code: Код для обработки в кабинете.
        message: Сообщение для оператора.

    """

    code: str
    message: str


class EquipmentSource(BaseModel):
    """
    Укажи происхождение позиции в утверждённом JSON.

    Attributes:
        page: Лист исходного PDF.
        source_y: Вертикальная точка в процентах от высоты.
        source_start_y: Верхняя граница в процентах от высоты.
        source_end_y: Нижняя граница в процентах от высоты.
        source_left_x: Левая граница в процентах от ширины.
        source_right_x: Правая граница в процентах от ширины.
        quantity_raw: Печатное количество с указателем примечания, если он был.

    """

    page: int
    source_y: Coordinate
    source_start_y: Coordinate
    source_end_y: Coordinate
    source_left_x: Coordinate
    source_right_x: Coordinate
    quantity_raw: str | None = Field(
        None, description="Количество в исходной записи с отметкой о примечании"
    )


class Equipment(BaseModel):
    """
    Передай одну утверждённую строку в учётную систему.

    Attributes:
        id: Идентификатор строки.
        name: Название оборудования.
        position: Обозначение в таблице, если есть.
        quantity: Количество с точкой в дробной записи.
        unit: Единица количества, если указана.
        characteristics: Заполненные характеристики.
        source: Номер листа и привязка на скане.
        origin: Кто добавил позицию.
        edited: Отметка правки машинной находки.

    """

    id: str
    name: str
    position: str | None
    quantity: str
    unit: str | None
    characteristics: dict[str, str]
    source: EquipmentSource
    origin: Literal["luna", "operator"] = "luna"
    edited: bool = False


class EquipmentExport(BaseModel):
    """
    Зафиксируй утверждённую версию перечня оборудования.

    Attributes:
        schema_version: Версия формата обмена.
        document_id: Идентификатор документа.
        source_file: Имя исходного PDF.
        source_sha256: Хеш исходного PDF.
        revision: Утверждённая ревизия документа.
        pages_checked: Количество подтверждённых листов.
        items: Утверждённые позиции оборудования.

    """

    schema_version: Literal["ocr.equipment.v1"]
    document_id: str
    source_file: str
    source_sha256: str
    revision: int
    pages_checked: int
    items: list[Equipment]


def present(value: str) -> str | None:
    """
    Преобразуй пустое поле и прочерк в отсутствие значения.

    Args:
        value: значение из рабочей таблицы.

    Returns:
        Заполненное значение либо None.

    """
    return value if value not in ("", "-", MISSING) else None


def equipment_row(row: Item) -> Equipment:
    """
    Подготовь утверждённую позицию к выгрузке.

    Args:
        row: рабочая позиция с координатами и происхождением.

    Returns:
        Позиция с заполненными характеристиками и нормализованным количеством.

    """
    data = row.model_dump()
    characteristics = {
        field: value
        for field in ATTRIBUTES
        if (value := present(data[field])) is not None
    }
    return Equipment(
        id=row.id,
        name=row.name,
        position=present(row.position),
        quantity=row.quantity.replace(",", "."),
        unit=present(row.unit),
        characteristics=characteristics,
        source=EquipmentSource(
            page=row.page,
            quantity_raw=row.quantity_raw,
            **{field: data[field] for field in SOURCE_FIELDS},
        ),
        origin=row.origin,
        edited=row.edited,
    )


def make_export(
    document: Mapping[str, object], revision: int, total: int, items: list[Item]
) -> dict[str, object]:
    """
    Собери перечень из одного подтверждённого снимка документа.

    Args:
        document: метаданные документа.
        revision: утверждённая ревизия.
        total: число подтверждённых листов.
        items: утверждённые позиции.

    Returns:
        Данные выгрузки для сериализации в JSON.

    """
    return EquipmentExport.model_validate(
        {
            "schema_version": "ocr.equipment.v1",
            "document_id": document["id"],
            "source_file": document["source"],
            "source_sha256": document["sha256"],
            "revision": revision,
            "pages_checked": total,
            "items": [equipment_row(row) for row in items],
        }
    ).model_dump()
