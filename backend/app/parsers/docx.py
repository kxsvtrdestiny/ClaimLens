from io import BytesIO
from zipfile import ZipFile

from docx import Document
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from .common import Fragment, ParseError
from .ocr import ImageOCR


def image_fragments(paragraph, locator, ocr):
    if not ocr.executable:
        return
    for index, item in enumerate(paragraph._p.xpath(".//a:blip"), 1):
        rel_id = item.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
        )
        part = paragraph.part.related_parts.get(rel_id)
        if part is None or part.content_type not in {
            "image/png",
            "image/jpeg",
            "image/tiff",
            "image/bmp",
        }:
            continue
        content = ocr.recognize(part.blob)
        if content:
            yield Fragment(content, {**locator, "ocr": True, "image": index})


def table_fragments(table, locator, ocr):
    for row_index, row in enumerate(table.rows, 1):
        column = row.grid_cols_before
        for raw_cell in row._tr.tc_lst:
            cell = _Cell(raw_cell, table)
            column += 1
            position = {**locator, "row": row_index, "column": column}
            for index, paragraph in enumerate(cell.paragraphs, 1):
                if paragraph.text.strip():
                    yield Fragment(
                        paragraph.text,
                        {
                            **position,
                            "cell_paragraph": index,
                        },
                        "table_cell",
                    )
                yield from image_fragments(paragraph, {**position, "cell_paragraph": index}, ocr)
            for index, nested in enumerate(cell.tables, 1):
                yield from table_fragments(nested, {"parent": position, "table": index}, ocr)
            column += raw_cell.grid_span - 1


def parse(data):
    with ZipFile(BytesIO(data)) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > 100 * 1024 * 1024:
            raise ParseError("Expanded DOCX exceeds 100 MiB")
    document = Document(BytesIO(data))
    ocr = ImageOCR()
    paragraph_index = table_index = 0
    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            paragraph_index += 1
            if item.text.strip():
                yield Fragment(item.text, {"paragraph": paragraph_index})
            yield from image_fragments(item, {"paragraph": paragraph_index}, ocr)
        elif isinstance(item, Table):
            table_index += 1
            yield from table_fragments(item, {"table": table_index}, ocr)
