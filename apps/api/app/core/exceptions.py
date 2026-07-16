from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class ContextDeskError(Exception):
    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class ResourceNotFoundError(ContextDeskError):
    def __init__(self, resource: str, identifier: str) -> None:
        super().__init__(
            message=f"{resource} not found: {identifier}",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class ConflictError(ContextDeskError):
    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class AuthenticationError(ContextDeskError):
    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__(message=message, status_code=status.HTTP_401_UNAUTHORIZED)


class AuthorizationError(ContextDeskError):
    def __init__(self, message: str = "Insufficient permissions") -> None:
        super().__init__(message=message, status_code=status.HTTP_403_FORBIDDEN)


class InvalidDocumentTypeError(ContextDeskError):
    def __init__(self, message: str = "Unsupported document type") -> None:
        super().__init__(message=message, status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)


class InvalidRequestError(ContextDeskError):
    def __init__(self, message: str = "Invalid request") -> None:
        super().__init__(message=message, status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)


class DocumentTooLargeError(ContextDeskError):
    def __init__(self, message: str = "Document exceeds the configured size limit") -> None:
        super().__init__(message=message, status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)


class InvalidDocumentStateError(ContextDeskError):
    def __init__(self, message: str = "Invalid document state") -> None:
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class StorageOperationError(ContextDeskError):
    def __init__(self, message: str = "Storage operation failed") -> None:
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class DocumentUploadIncompleteError(ContextDeskError):
    def __init__(self, message: str = "Document upload is incomplete") -> None:
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class StorageObjectNotFoundError(ContextDeskError):
    def __init__(self, message: str = "Storage object was not found") -> None:
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class ProcessingConflictError(ContextDeskError):
    def __init__(self, message: str = "Document processing conflict") -> None:
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class DocumentProcessingUnavailableError(ContextDeskError):
    def __init__(self, message: str = "Document processing is unavailable") -> None:
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class DocumentContentUnavailableError(ContextDeskError):
    def __init__(self, message: str = "Extracted content is not available") -> None:
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class EmbeddingConfigurationError(ContextDeskError):
    def __init__(self, message: str = "Embedding provider is not configured") -> None:
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class EmbeddingProviderError(ContextDeskError):
    def __init__(
        self,
        message: str = "Embedding provider request failed",
        *,
        category: str = "provider_error",
    ) -> None:
        self.category = category
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class EmbeddingResponseError(ContextDeskError):
    def __init__(
        self,
        message: str = "Embedding provider returned an invalid response",
        *,
        category: str = "unexpected_provider_response",
    ) -> None:
        self.category = category
        super().__init__(message=message, status_code=status.HTTP_502_BAD_GATEWAY)


class GenerationConfigurationError(ContextDeskError):
    def __init__(self, message: str = "Generation provider is not configured") -> None:
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class GenerationProviderError(ContextDeskError):
    def __init__(
        self,
        message: str = "Generation provider request failed",
        *,
        category: str = "provider_error",
    ) -> None:
        self.category = category
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class GenerationResponseError(ContextDeskError):
    def __init__(
        self,
        message: str = "Generation provider returned an invalid response",
        *,
        category: str = "unexpected_provider_response",
    ) -> None:
        self.category = category
        super().__init__(message=message, status_code=status.HTTP_502_BAD_GATEWAY)


class DocumentExtractionError(Exception):
    error_code = "extraction_failed"
    is_transient = False

    def __init__(self, message: str = "Document extraction failed") -> None:
        self.message = message
        super().__init__(message)


class UnsupportedDocumentFormatError(DocumentExtractionError):
    error_code = "unsupported_format"

    def __init__(self, message: str = "Unsupported document format") -> None:
        super().__init__(message)


class CorruptDocumentError(DocumentExtractionError):
    error_code = "corrupt_document"

    def __init__(self, message: str = "Document is corrupt or invalid") -> None:
        super().__init__(message)


class EmptyDocumentContentError(DocumentExtractionError):
    error_code = "empty_content"

    def __init__(self, message: str = "Document does not contain extractable text") -> None:
        super().__init__(message)


class DocumentContentTooLargeError(DocumentExtractionError):
    error_code = "content_too_large"

    def __init__(self, message: str = "Extracted content exceeds configured limit") -> None:
        super().__init__(message)


class StorageDownloadError(DocumentExtractionError):
    error_code = "storage_download_failed"
    is_transient = True

    def __init__(self, message: str = "Could not download document for processing") -> None:
        super().__init__(message)


async def contextdesk_exception_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    if not isinstance(exc, ContextDeskError):
        raise exc

    headers = {}
    if exc.status_code == status.HTTP_401_UNAUTHORIZED:
        headers["WWW-Authenticate"] = "Bearer"
    retry_after = getattr(exc, "retry_after_seconds", None)
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message},
        headers=headers or None,
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ContextDeskError, contextdesk_exception_handler)
