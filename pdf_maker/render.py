"""Отрисовка одной страницы готового PDF без временных файлов."""
from contextlib import closing

import pypdfium2 as pdfium
from PIL import Image


def render_page(data: bytes, index: int, width: int, height: int, zoom: float) -> tuple[Image.Image, int]:
    with closing(pdfium.PdfDocument(data)) as document:
        with closing(document[index]) as page:
            w, h = page.get_size()
            # Ограничиваем память на больших экранах при максимальном увеличении.
            scale = min(min(width / w, height / h) * zoom, 4096 / max(w, h))
            with closing(page.render(scale=scale)) as bitmap:
                return bitmap.to_pil().copy(), len(document)
