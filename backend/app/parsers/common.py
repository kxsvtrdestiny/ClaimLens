from dataclasses import dataclass


class ParseError(ValueError):
    pass


@dataclass(frozen=True)
class Fragment:
    content: str
    locator: dict
    evidence_type: str = "text"


def decode_text(data: bytes) -> str:
    text = data.decode("utf-8-sig")
    if "\x00" in text:
        raise ParseError("Text contains NUL bytes")
    return text
