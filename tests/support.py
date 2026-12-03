"""
Подготовь воспроизводимые тестовые исходники.

Интеграционные сценарии используют синтетический PDF без рабочих документов.
"""

import io

from PIL import Image


def input_pdf() -> bytes:
    """
    Собери небольшой PDF для тестов загрузки и распознавания.

    Returns:
        Байты синтетического исходника.

    """
    buf = io.BytesIO()
    with (
        Image.new("RGB", (240, 320), "white") as first,
        Image.new("RGB", (280, 320), "white") as second,
    ):
        first.save(buf, format="PDF", save_all=True, append_images=[second])
    return buf.getvalue()
