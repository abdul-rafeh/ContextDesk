import zipfile

import pytest
from docx import Document as DocxDocument
from pypdf import PdfWriter

from app.core.exceptions import CorruptDocumentError, EmptyDocumentContentError
from app.services.extraction import (
    DocxTextExtractor,
    MarkdownTextExtractor,
    PdfTextExtractor,
    PlainTextExtractor,
    TextNormalizationService,
)


def test_normalization_is_deterministic_and_preserves_paragraphs() -> None:
    service = TextNormalizationService()
    text = "Cafe\u0301\r\n\r\n\r\nHello\t world\x00\u0007"

    normalized = service.normalize(text)

    assert normalized == "Café\n\nHello\t world"
    assert service.normalize(text) == normalized
    assert service.word_count(normalized) == 3


def test_plain_text_extractor_handles_utf8_bom_and_line_endings(tmp_path) -> None:
    path = tmp_path / "notes.txt"
    path.write_bytes(b"\xef\xbb\xbfFirst line\r\nSecond line")

    result = PlainTextExtractor().extract(path)

    assert "First line" in result.text
    assert result.metadata["encoding"] == "utf-8-sig"


def test_plain_text_extractor_rejects_binary_content(tmp_path) -> None:
    path = tmp_path / "binary.txt"
    path.write_bytes(b"\x00" * 100)

    with pytest.raises(CorruptDocumentError):
        PlainTextExtractor().extract(path)


def test_markdown_extractor_preserves_source_structure(tmp_path) -> None:
    path = tmp_path / "readme.md"
    path.write_text("# Heading\n\n- Item\n\n```python\nprint('safe')\n```", encoding="utf-8")

    result = MarkdownTextExtractor().extract(path)

    assert "# Heading" in result.text
    assert "```python" in result.text
    assert result.extraction_method == "markdown_text"


def test_docx_extractor_extracts_paragraphs_and_tables(tmp_path) -> None:
    path = tmp_path / "handbook.docx"
    document = DocxDocument()
    document.add_paragraph("Employee handbook")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Policy"
    table.cell(0, 1).text = "Owner"
    document.save(path)

    result = DocxTextExtractor().extract(path)

    assert "Employee handbook" in result.text
    assert "Policy | Owner" in result.text
    assert result.metadata["paragraph_count"] == 1
    assert result.metadata["table_count"] == 1


def test_docx_extractor_rejects_invalid_container(tmp_path) -> None:
    path = tmp_path / "bad.docx"
    path.write_text("not a zip", encoding="utf-8")

    with pytest.raises(CorruptDocumentError):
        DocxTextExtractor().extract(path)


def test_docx_extractor_rejects_missing_document_xml(tmp_path) -> None:
    path = tmp_path / "bad.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types />")

    with pytest.raises(CorruptDocumentError):
        DocxTextExtractor().extract(path)


def test_pdf_extractor_rejects_invalid_signature(tmp_path) -> None:
    path = tmp_path / "bad.pdf"
    path.write_bytes(b"not a pdf")

    with pytest.raises(CorruptDocumentError):
        PdfTextExtractor().extract(path)


def test_pdf_extractor_rejects_no_text_pdf(tmp_path) -> None:
    path = tmp_path / "empty.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    with path.open("wb") as output:
        writer.write(output)

    with pytest.raises(EmptyDocumentContentError):
        PdfTextExtractor().extract(path)
