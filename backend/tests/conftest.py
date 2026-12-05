from io import BytesIO

import pymupdf
import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def samples():
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 60), "PDF evidence")
        pdf_bytes = pdf.tobytes()
    word = Document()
    word.add_paragraph("首段证据")
    word.add_table(rows=1, cols=1).cell(0, 0).text = "表格证据"
    buffer = BytesIO()
    word.save(buffer)
    return {
        "pdf": pdf_bytes,
        "docx": buffer.getvalue(),
        "csv": 'name,value\r\n"A\r\nB",42\r\nC,21\r\n'.encode(),
        "txt": "甲\r\n\r\n乙".encode("utf-8-sig"),
    }


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, 100_000)) as client:
        yield client
