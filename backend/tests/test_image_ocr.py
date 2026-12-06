import shutil
from io import BytesIO

import pymupdf
import pytest
from docx import Document
from docx.shared import Inches

from app.parsers import parse_file


@pytest.mark.skipif(
    shutil.which("tesseract") is None, reason="Optional local OCR engine unavailable"
)
@pytest.mark.parametrize("file_type", ["pdf", "docx"])
def test_image_text_is_extracted_with_locations(monkeypatch, file_type):
    monkeypatch.setenv("CLAIMLENS_OCR_LANGUAGES", "eng")
    with pymupdf.open() as label:
        page = label.new_page(width=350, height=110)
        page.insert_text((20, 60), "Sample temperature 42 C", fontsize=22)
        png = page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")
    if file_type == "pdf":
        with pymupdf.open() as scanned:
            page = scanned.new_page(width=350, height=110)
            page.insert_image(page.rect, stream=png)
            data = scanned.tobytes()
    else:
        word = Document()
        word.add_paragraph("Calibration photograph")
        word.add_picture(BytesIO(png), width=Inches(4))
        buffer = BytesIO()
        word.save(buffer)
        data = buffer.getvalue()

    found = [item for item in parse_file(file_type, data) if item.locator.get("ocr")]
    (item,) = found
    assert "temperature 42" in item.content
    assert item.locator["image"] == 1
    if file_type == "pdf":
        assert item.locator["page"] == 1
        assert len(item.locator["bbox"]) == 4
    else:
        assert item.locator["paragraph"] == 2


def test_explicit_tesseract_path_works_without_path_lookup(tmp_path, monkeypatch):
    from app.parsers.ocr import ImageOCR

    executable = tmp_path / "tesseract.exe"
    executable.touch()
    monkeypatch.setenv("CLAIMLENS_OCR_LANGUAGES", "chi_sim+eng")
    monkeypatch.setenv("CLAIMLENS_TESSERACT_PATH", str(executable))
    monkeypatch.setenv("PATH", "")
    assert ImageOCR().executable == str(executable)
