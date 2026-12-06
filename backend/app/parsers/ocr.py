import re
import shutil
import subprocess
from pathlib import Path

from app.core.config import environment
from app.parsers.common import ParseError

MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_IMAGES = 80


class ImageOCR:
    def __init__(self):
        values = environment()
        language = values.get("CLAIMLENS_OCR_LANGUAGES") or ""
        self.language = language.strip()
        self.executable = None
        self.count = 0
        if not self.language:
            return
        if not re.fullmatch(r"[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*", self.language):
            raise ParseError("OCR languages must use a value such as chi_sim+eng")
        configured = (values.get("CLAIMLENS_TESSERACT_PATH") or "").strip()
        if configured:
            path = Path(configured)
            if not path.is_absolute() or not path.is_file():
                raise ParseError("CLAIMLENS_TESSERACT_PATH must point to the Tesseract executable")
            self.executable = str(path)
        else:
            self.executable = shutil.which("tesseract")
        if not self.executable:
            raise ParseError(
                "Tesseract was not found. Set CLAIMLENS_TESSERACT_PATH or add it to PATH."
            )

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
