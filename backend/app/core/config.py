import os
from pathlib import Path

from dotenv import dotenv_values

BACKEND = Path(__file__).resolve().parents[2]


def environment():
    return {**dotenv_values(BACKEND / ".env"), **os.environ}


def settings():
    values = environment()
    directory = BACKEND / (values.get("CLAIMLENS_DATA_DIR") or "storage")
    limit = int(values.get("CLAIMLENS_MAX_UPLOAD_BYTES") or 20 * 1024 * 1024)
    if limit < 1:
        raise ValueError("CLAIMLENS_MAX_UPLOAD_BYTES must be positive")
    return directory, limit
