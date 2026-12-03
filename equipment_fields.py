"""
Задай словарь полей оборудования.

Контракты API, нормализация ответа Luna и операторская форма используют одни имена
характеристик.
"""

MISSING = "—"
ATTRIBUTES = {
    "equipment_type": "Тип",
    "manufacturer_model": "Производитель / модель",
    "volume": "Объём",
    "connection_type": "Тип соединения",
    "flow_capacity": "Пропускная способность",
    "flow_rate": "Расход",
    "max_temperature": "Максимальная температура",
    "max_pressure": "Максимальное давление",
    "diameter": "Диаметр",
    "material": "Материал",
    "accuracy_class": "Класс точности",
    "protection_class": "Класс защиты",
    "other_characteristics": "Прочие характеристики",
}
BASE_FIELDS = ("position", "name", "quantity", "unit")
SOURCE_FIELDS = (
    "source_y",
    "source_start_y",
    "source_end_y",
    "source_left_x",
    "source_right_x",
)

FLAGS = ("from_previous", "to_next")
