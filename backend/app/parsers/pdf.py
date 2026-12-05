import pymupdf

from .common import Fragment, ParseError


def parse(data):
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
