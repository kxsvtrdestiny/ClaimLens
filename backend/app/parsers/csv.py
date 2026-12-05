import csv
from io import StringIO

from .common import Fragment, ParseError, decode_text


def parse(data):
    reader = csv.reader(StringIO(decode_text(data), newline=""), strict=True)
    header = next(reader, [])
    if not header or any(not name.strip() for name in header):
        raise ParseError("CSV requires a header with non-empty column names")
    while True:
        line = reader.line_num + 1
        row = next(reader, None)
        if row is None:
            return
        if not row:
            continue
        if len(row) != len(header):
            raise ParseError(f"CSV line {line} has a different number of fields from the header")
        for column, (name, value) in enumerate(zip(header, row, strict=True), 1):
            if value.strip():
                yield Fragment(
                    value,
                    {
                        "sheet": None,
                        "row": line,
                        "column": name,
                        "column_index": column,
                    },
                    "table_cell",
                )
