from __future__ import annotations

import re
import unicodedata
from pathlib import PurePath

from app.core.exceptions import DocumentTooLargeError, InvalidDocumentTypeError

MAX_FILENAME_LENGTH = 180

ALLOWED_DOCUMENT_TYPES: dict[str, set[str]] = {
    "pdf": {"application/pdf"},
    "txt": {"text/plain", "application/octet-stream"},
    "md": {"text/markdown", "text/x-markdown", "text/plain", "application/octet-stream"},
    "docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
}


def sanitize_filename(filename: str) -> str:
    normalized = unicodedata.normalize("NFKC", filename).replace("\x00", "")
    if "/" in normalized or "\\" in normalized:
        raise InvalidDocumentTypeError("Invalid filename")
    basename = PurePath(normalized).name
    basename = "".join(char for char in basename if char.isprintable())
    basename = re.sub(r"\s+", " ", basename).strip()
    basename = basename.replace("/", "-").replace("\\", "-")
    basename = re.sub(r"[^A-Za-z0-9._ -]", "-", basename)
    basename = re.sub(r"-{2,}", "-", basename).strip(" .-")

    if not basename or basename in {".", ".."} or ".." in basename:
        raise InvalidDocumentTypeError("Invalid filename")

    if len(basename) > MAX_FILENAME_LENGTH:
        stem, dot, extension = basename.rpartition(".")
        if dot:
            available = MAX_FILENAME_LENGTH - len(extension) - 1
            basename = f"{stem[:available].rstrip(' .-')}.{extension}"
        else:
            basename = basename[:MAX_FILENAME_LENGTH].rstrip(" .-")

    if not basename:
        raise InvalidDocumentTypeError("Invalid filename")
    return basename


def extract_extension(filename: str) -> str:
    if "." not in filename:
        raise InvalidDocumentTypeError("Document must include a supported file extension")
    extension = filename.rsplit(".", 1)[1].lower()
    if extension not in ALLOWED_DOCUMENT_TYPES:
        raise InvalidDocumentTypeError("Unsupported document extension")
    return extension


def validate_document_metadata(
    *,
    filename: str,
    mime_type: str,
    size_bytes: int,
    max_size_bytes: int,
) -> tuple[str, str, str]:
    safe_filename = sanitize_filename(filename)
    extension = extract_extension(safe_filename)
    normalized_mime_type = mime_type.strip().lower()

    if normalized_mime_type not in ALLOWED_DOCUMENT_TYPES[extension]:
        raise InvalidDocumentTypeError("Document MIME type does not match extension")
    if size_bytes <= 0:
        raise InvalidDocumentTypeError("Document must not be empty")
    if size_bytes > max_size_bytes:
        raise DocumentTooLargeError()

    return safe_filename, extension, normalized_mime_type
