import pymupdf

from .common import Fragment, ParseError
from .ocr import ImageOCR


def parse(data):
    ocr = ImageOCR()
    with pymupdf.open(stream=data, filetype="pdf") as document:
        if not document.is_pdf or document.is_repaired or document.needs_pass:
            raise ParseError("PDF is damaged, encrypted, or invalid")
        for page in document:
            start = 0
            for index, block in enumerate(page.get_text("blocks"), 1):
                content = block[4]
                if block[6] == 0 and content.strip():
                    yield Fragment(
                        content,
                        {
                            "page": page.number + 1,
                            "paragraph": index,
                            "char_start": start,
                            "char_end": start + len(content),
                            "bbox": list(block[:4]),
                        },
                    )
                if block[6] == 0:
                    start += len(content)

            if ocr.executable:
                for index, image in enumerate(page.get_image_info(), 1):
                    rect = pymupdf.Rect(image["bbox"]) & page.rect
                    if rect.is_empty:
                        continue
                    zoom = min(2.2, 2000 / max(rect.width, rect.height))
                    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=rect)
                    content = ocr.recognize(pixmap.tobytes("png"))
                    if content and content not in page.get_text():
                        yield Fragment(
                            content,
                            {
                                "page": page.number + 1,
                                "paragraph": index,
                                "bbox": list(rect),
                                "ocr": True,
                                "image": index,
                            },
                        )
