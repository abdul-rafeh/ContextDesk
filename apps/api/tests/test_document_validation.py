import pytest

from app.core.exceptions import DocumentTooLargeError, InvalidDocumentTypeError
from app.utils.documents import sanitize_filename, validate_document_metadata


@pytest.mark.parametrize(
    ("filename", "mime_type", "extension"),
    [
        ("policy.pdf", "application/pdf", "pdf"),
        ("notes.txt", "text/plain", "txt"),
        ("readme.md", "text/markdown", "md"),
        (
            "handbook.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "docx",
        ),
    ],
)
def test_supported_document_metadata(filename: str, mime_type: str, extension: str) -> None:
    safe_filename, detected_extension, normalized_mime_type = validate_document_metadata(
        filename=filename,
        mime_type=mime_type,
        size_bytes=1024,
        max_size_bytes=20 * 1024 * 1024,
    )

    assert safe_filename == filename
    assert detected_extension == extension
    assert normalized_mime_type == mime_type


def test_filename_sanitization_removes_paths_and_control_characters() -> None:
    assert sanitize_filename("Quarterly\u0000 Plan.pdf") == "Quarterly Plan.pdf"


@pytest.mark.parametrize(
    ("filename", "mime_type", "size_bytes"),
    [
        ("script.exe", "application/octet-stream", 10),
        ("policy.pdf", "text/plain", 10),
        ("empty.pdf", "application/pdf", 0),
        ("../policy.pdf", "application/pdf", 10),
    ],
)
def test_invalid_document_metadata_is_rejected(
    filename: str,
    mime_type: str,
    size_bytes: int,
) -> None:
    with pytest.raises(InvalidDocumentTypeError):
        validate_document_metadata(
            filename=filename,
            mime_type=mime_type,
            size_bytes=size_bytes,
            max_size_bytes=20,
        )


def test_oversized_document_is_rejected() -> None:
    with pytest.raises(DocumentTooLargeError):
        validate_document_metadata(
            filename="policy.pdf",
            mime_type="application/pdf",
            size_bytes=21,
            max_size_bytes=20,
        )
