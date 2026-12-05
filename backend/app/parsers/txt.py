from .common import Fragment, decode_text


def parse(data):
    start = 0
    for line_number, line in enumerate(decode_text(data).splitlines(keepends=True), 1):
        content = line.rstrip("\r\n")
        if content.strip():
            yield Fragment(
                content,
                {
                    "line": line_number,
                    "char_start": start,
                    "char_end": start + len(content),
                },
            )
        start += len(line)
