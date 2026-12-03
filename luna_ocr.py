"""
Подготовь изображение и распознай один лист через Luna.

Адаптер передаёт скан с координатной шкалой в Responses API, нормализует привязку строк
и рассчитывает стоимость по токенам.
"""

import base64
import io
import json
from decimal import Decimal
from pathlib import Path
from time import monotonic
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from equipment_fields import ATTRIBUTES, BASE_FIELDS, FLAGS, SOURCE_FIELDS
from ocr_primitives import request_openai

MODEL = "gpt-6-luna"
PROMPT_PATH = Path(__file__).with_name("LUNA-SINGLE-PASS-PROMPT.txt")

ITEM_PROPERTIES = {
    **{field: {"type": "string"} for field in (*BASE_FIELDS, *ATTRIBUTES)},
    **{field: {"type": "boolean"} for field in FLAGS},
    **{field: {"type": ["integer", "null"]} for field in SOURCE_FIELDS},
}
SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": ITEM_PROPERTIES,
                "required": list(ITEM_PROPERTIES),
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}


def marked_image(original: Image.Image) -> str:
    """
    Нанеси координатную шкалу по краям копии скана.

    Args:
        original: исходное изображение без шкалы.

    Returns:
        JPEG с координатной разметкой в виде data URL.

    """
    gutter = max(60, original.width // 19)
    top = max(60, original.height // 25)
    right, bottom = gutter + original.width, top + original.height
    tagged = Image.new("RGB", (right + gutter, bottom + top), "#fcf7f1")
    tagged.paste(original, (gutter, top))
    draw = ImageDraw.Draw(tagged)
    font = ImageFont.load_default(size=max(20, gutter // 3))
    draw.rectangle(
        (gutter - 2, top - 2, right + 1, bottom + 1), outline="#a6553b", width=2
    )
    for tick in range(0, 101, 2):
        y = top + round(tick * original.height / 100)
        draw.line((gutter - 20, y, gutter - 2, y), fill="#a6553b", width=3)
        draw.line((right + 1, y, right + 19, y), fill="#a6553b", width=3)
        draw.text((gutter - 27, y), str(tick), anchor="rm", font=font, fill="#7d291a")
        draw.text((right + 26, y), str(tick), anchor="lm", font=font, fill="#7d291a")
    for tick in range(0, 101, 5):
        x = gutter + round(tick * original.width / 100)
        draw.line((x, top - 17, x, top - 2), fill="#a6553b", width=3)
        draw.line((x, bottom + 1, x, bottom + 16), fill="#a6553b", width=3)
        draw.text((x, top - 20), str(tick), anchor="mb", font=font, fill="#7d291a")
        draw.text((x, bottom + 19), str(tick), anchor="mt", font=font, fill="#7d291a")
    buffer = io.BytesIO()
    tagged.save(buffer, format="JPEG", quality=91)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode(
        "ascii"
    )


def extract(page: int, image: str, key: str, prompt: str) -> dict[str, Any]:
    """
    Запроси у Luna список оборудования с одного листа.

    Args:
        page: физический номер листа.
        image: JPEG со шкалой в виде data URL.
        key: ключ OpenAI.
        prompt: инструкция модели для документа.

    Returns:
        Результат попытки с позициями, временем и доступными метриками стоимости.

    Raises:
        OpenAIUnavailableError: ключ, доступ к модели или лимит блокируют запрос.
        ProviderError: запрос не выполнен или ответ не разобран.

    """
    started = monotonic()
    response = request_openai(
        {
            "model": MODEL,
            "store": False,
            "reasoning": {"effort": "none"},
            "max_output_tokens": 9000,
            "input": [
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {"type": "input_image", "image_url": image, "detail": "high"},
                    ],
                }
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "equipment_with_source",
                    "strict": True,
                    "schema": SCHEMA,
                }
            },
        },
        key,
    )
    usage = response.get("usage")
    metric: dict[str, Any] = {
        "page": page,
        "status": response["status"],
        "usage": usage,
        "seconds": round(monotonic() - started, 3),
        "cost_usd": str(cost(usage)) if usage else None,
        "items": [],
    }
    if response["status"] != "completed":
        metric["incomplete_details"] = response.get("incomplete_details")
        return metric
    raw = "".join(
        part["text"]
        for item in response["output"]
        for part in item.get("content", [])
        if part["type"] == "output_text"
    )
    if not raw:
        metric["status"] = "no_output"
        return metric
    metric["items"] = [
        {**_source_geometry(row), "id": f"p{page}-{index}", "page": page}
        for index, row in enumerate(json.loads(raw)["items"], start=1)
    ]
    return metric


def _source_geometry(row: dict[str, Any]) -> dict[str, Any]:
    """
    Нормализуй границы найденной строки.

    Args:
        row: позиция из ответа модели.

    Returns:
        Та же позиция с приведёнными координатами.

    """
    for field in SOURCE_FIELDS:
        if row[field] is not None and not 0 <= row[field] <= 100:
            row[field] = None
    _normalize_span(row, "source_left_x", "source_right_x")
    _normalize_span(row, "source_start_y", "source_end_y", center="source_y")
    return row


def _normalize_span(
    row: dict[str, Any], start: str, end: str, *, center: str | None = None
) -> None:
    """
    Очисти отсутствующую или некорректную пару границ.

    Args:
        row: изменяемая позиция.
        start: имя поля начала диапазона.
        end: имя поля конца диапазона.
        center: опорная координата, если нужна проверка попадания.

    """
    lo, hi = row[start], row[end]
    if lo is None or hi is None or lo >= hi:
        row[start] = row[end] = None
    elif center and (row[center] is None or not lo <= row[center] <= hi):
        row[center] = (lo + hi) / 2


def cost(usage: dict[str, Any], decisions: bool = False) -> Decimal:
    """
    Рассчитай стоимость запроса Standard в долларах США.

    Args:
        usage: счётчики входных, кешированных и выходных токенов.
        decisions: признак применения тарифа Decisions.

    Returns:
        Стоимость использованных токенов.

    Raises:
        ValueError: кешированных токенов больше, чем входных.

    """
    details = usage["input_tokens_details"]
    read = int(details.get("cached_tokens", 0))
    write = int(details.get("cache_write_tokens", 0))
    write_long = int(
        details.get("cache_write_tokens_details", {}).get("ttl_12h_tokens", 0)
    )
    uncached = int(usage["input_tokens"]) - read - write
    if uncached < 0 or not 0 <= write_long <= write:
        raise ValueError("Счётчики кеша превышают число входных токенов")
    output = 0 if decisions else int(usage["output_tokens"])
    return (
        uncached * Decimal("0.10")
        + read * Decimal("0.01")
        + (write - write_long) * Decimal("0.125")
        + write_long * Decimal("0.25")
        + output * Decimal("0.50")
    ) / 1_000_000
