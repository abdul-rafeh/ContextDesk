from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from docx import Document as DocxDocument
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.exceptions import (
    CorruptDocumentError,
    EmptyDocumentContentError,
    UnsupportedDocumentFormatError,
)


@dataclass(frozen=True)
class TextExtractionResult:
    text: str
    extraction_method: str
    page_count: int | None = None
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class TextExtractor(Protocol):
    extraction_method: str

    def extract(self, path: Path) -> TextExtractionResult: ...


class PdfTextExtractor:
    extraction_method = "pypdf"

    def extract(self, path: Path) -> TextExtractionResult:
        if path.read_bytes()[:5] != b"%PDF-":
            raise CorruptDocumentError("Invalid PDF signature")

        try:
            reader = PdfReader(str(path), strict=False)
        except (PdfReadError, OSError, ValueError) as exc:
            raise CorruptDocumentError("Could not read PDF document") from exc

        pages: list[str] = []
        page_metadata: list[dict[str, int]] = []
        empty_pages: list[int] = []
        for index, page in enumerate(reader.pages, start=1):
            try:
                page_text = page.extract_text() or ""
            except Exception as exc:
                raise CorruptDocumentError("Could not extract PDF text") from exc
            page_text = page_text.strip()
            if not page_text:
                empty_pages.append(index)
            pages.append(page_text)
            page_metadata.append(
                {
                    "page_number": index,
                    "character_count": len(page_text),
                }
            )

        text = "\n\n".join(page for page in pages if page)
        warnings = ["empty_page"] if empty_pages else []
        if not text.strip():
            raise EmptyDocumentContentError("PDF does not contain extractable text")
        return TextExtractionResult(
            text=text,
            extraction_method=self.extraction_method,
            page_count=len(reader.pages),
            warnings=warnings,
            metadata={
                "pages": page_metadata,
                "empty_pages": empty_pages,
            },
        )


class DocxTextExtractor:
    extraction_method = "python-docx"

    def extract(self, path: Path) -> TextExtractionResult:
        self._validate_docx(path)
        try:
            document = DocxDocument(str(path))
        except Exception as exc:
            raise CorruptDocumentError("Could not read DOCX document") from exc

        parts: list[str] = []
        paragraph_count = 0
        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if text:
                parts.append(text)
                paragraph_count += 1

        table_count = 0
        table_cell_count = 0
        for table in document.tables:
            table_count += 1
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    table_cell_count += len(cells)
                    parts.append(" | ".join(cells))

        text = "\n\n".join(parts)
        if not text.strip():
            raise EmptyDocumentContentError("DOCX does not contain extractable text")
        return TextExtractionResult(
            text=text,
            extraction_method=self.extraction_method,
            metadata={
                "paragraph_count": paragraph_count,
                "table_count": table_count,
                "table_cell_count": table_cell_count,
            },
        )

    def _validate_docx(self, path: Path) -> None:
        if not zipfile.is_zipfile(path):
            raise CorruptDocumentError("DOCX is not a valid ZIP container")
        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
        except zipfile.BadZipFile as exc:
            raise CorruptDocumentError("DOCX ZIP container is corrupt") from exc
        if "[Content_Types].xml" not in names or "word/document.xml" not in names:
            raise CorruptDocumentError("DOCX container is missing required document parts")


class PlainTextExtractor:
    extraction_method = "plain_text"

    def extract(self, path: Path) -> TextExtractionResult:
        raw = path.read_bytes()
        text = self._decode_text(raw)
        if not text.strip():
            raise EmptyDocumentContentError("Text file is empty")
        return TextExtractionResult(
            text=text,
            extraction_method=self.extraction_method,
            metadata={"encoding": self._detect_encoding(raw)},
        )

    def _decode_text(self, raw: bytes) -> str:
        if not raw:
            raise EmptyDocumentContentError("Text file is empty")
        if raw.count(b"\x00") > max(8, len(raw) // 100):
            raise CorruptDocumentError("Text file appears to contain binary data")
        encoding = self._detect_encoding(raw)
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError as exc:
            raise CorruptDocumentError("Text file encoding is not supported") from exc

    def _detect_encoding(self, raw: bytes) -> str:
        if raw.startswith(b"\xef\xbb\xbf"):
            return "utf-8-sig"
        if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
            return "utf-16"
        return "utf-8"


class MarkdownTextExtractor(PlainTextExtractor):
    extraction_method = "markdown_text"


class TextExtractionService:
    def __init__(self) -> None:
        self.extractors: dict[str, TextExtractor] = {
            "pdf": PdfTextExtractor(),
            "docx": DocxTextExtractor(),
            "txt": PlainTextExtractor(),
            "md": MarkdownTextExtractor(),
        }

    def extract(self, *, path: Path, file_extension: str) -> TextExtractionResult:
        extractor = self.extractors.get(file_extension.lower())
        if extractor is None:
            raise UnsupportedDocumentFormatError("Unsupported document extension")
        return extractor.extract(path)
