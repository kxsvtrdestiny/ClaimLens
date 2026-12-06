import re
import shutil
import subprocess

from app.core.config import environment
from app.parsers.common import ParseError

MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_IMAGES = 80


class ImageOCR:
    def __init__(self):
        values = environment()
        language = values.get("CLAIMLENS_OCR_LANGUAGES") or ""
        self.language = language.strip()
        self.executable = shutil.which("tesseract") if self.language else None
        self.count = 0
        if self.language and (
            not re.fullmatch(r"[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*", self.language)
            or not self.executable
        ):
            raise ParseError("OCR requires Tesseract on PATH and valid language packs")

    def recognize(self, image):
        if not self.executable:
            return ""
        self.count += 1
        if self.count > MAX_IMAGES or len(image) > MAX_IMAGE_BYTES:
            raise ParseError("Document exceeds the OCR image limit")
        try:
            result = subprocess.run(
                [self.executable, "stdin", "stdout", "-l", self.language, "--psm", "11"],
                input=image,
                capture_output=True,
                timeout=20,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ParseError("Local OCR could not process an image") from error
        if result.returncode:
            raise ParseError(
                "Local OCR failed. Check the configured language packs and image format."
            )
        return result.stdout.decode("utf-8", errors="replace").strip()
