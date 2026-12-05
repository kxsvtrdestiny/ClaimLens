import pymupdf
import pytest

from app.parsers import parse_file
from app.parsers.common import ParseError


def test_pdf_location(samples):
    (fragment,) = parse_file("pdf", samples["pdf"])
    assert fragment.content == "PDF evidence\n"
    assert fragment.locator["page"] == fragment.locator["paragraph"] == 1
    assert fragment.locator["char_end"] == len(fragment.content)
    assert len(fragment.locator["bbox"]) == 4


def test_docx_locations(samples):
    paragraph, cell = parse_file("docx", samples["docx"])
    assert paragraph.content == "首段证据"
    assert paragraph.locator == {"paragraph": 1}
    assert cell.content == "表格证据"
    assert cell.locator == {"table": 1, "row": 1, "column": 1, "cell_paragraph": 1}


def test_csv_multiline_location(samples):
    fragments = parse_file("csv", samples["csv"])
    assert [item.content for item in fragments] == ["A\r\nB", "42", "C", "21"]
    assert fragments[1].locator == {
        "sheet": None,
        "row": 2,
        "column": "value",
        "column_index": 2,
    }
    assert fragments[2].locator["row"] == 4


def test_txt_unicode_offsets(samples):
    fragments = parse_file("txt", samples["txt"])
    text = samples["txt"].decode("utf-8-sig")
    assert [item.locator["line"] for item in fragments] == [1, 3]
    for item in fragments:
        assert text[item.locator["char_start"] : item.locator["char_end"]] == item.content


@pytest.mark.parametrize(
    ("kind", "data"),
    [
        ("txt", b""),
        ("txt", b"  "),
        ("txt", b"\xff"),
        ("txt", b"x\x00y"),
        ("pdf", b"bad"),
        ("docx", b"bad"),
        ("csv", b'a,b\n"bad'),
        ("csv", b"a,b\n1,2\n3"),
        ("csv", b"a,b\n"),
    ],
)
def test_invalid_files(kind, data):
    with pytest.raises(ParseError):
        parse_file(kind, data)


def test_image_only_or_blank_pdf_has_no_evidence():
    with pymupdf.open() as pdf:
        pdf.new_page()
        with pytest.raises(ParseError, match="no extractable evidence"):
            parse_file("pdf", pdf.tobytes())
