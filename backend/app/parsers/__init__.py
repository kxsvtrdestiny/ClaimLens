import csv as csv_lib
from zipfile import BadZipFile

import pymupdf
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError

from . import csv, docx, pdf, txt
from .common import ParseError

PARSERS = {"pdf": pdf.parse, "docx": docx.parse, "csv": csv.parse, "txt": txt.parse}
MAX_FRAGMENTS = 100_000


def parse_file(file_type, data):
    if not data:
        raise ParseError("File is empty")
    fragments = []
    try:
        for fragment in PARSERS[file_type](data):
            if len(fragments) >= MAX_FRAGMENTS:
                raise ParseError("File exceeds the evidence fragment limit")
            fragments.append(fragment)
    except (
        UnicodeError,
        csv_lib.Error,
        BadZipFile,
        PackageNotFoundError,
        XMLSyntaxError,
        KeyError,
        ValueError,
        RuntimeError,
        NotImplementedError,
        OverflowError,
        pymupdf.FileDataError,
    ) as error:
        if isinstance(error, ParseError):
            raise
        raise ParseError(f"Invalid or unreadable {file_type.upper()} file") from error
    if not fragments:
        raise ParseError("File contains no extractable evidence")
    return fragments
