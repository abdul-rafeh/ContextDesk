from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import (
    StorageDownloadError,
    StorageObjectNotFoundError,
    StorageOperationError,
)


@dataclass(frozen=True)
class SignedUpload:
    path: str
    token: str
    signed_url: str | None = None


@dataclass(frozen=True)
class StorageObjectInfo:
    size_bytes: int | None
    mime_type: str | None = None


@dataclass(frozen=True)
class SignedDownload:
    signed_url: str
    expires_in: int


@dataclass(frozen=True)
class DownloadedObject:
    path: Path
    size_bytes: int


class DocumentStorageService:
    def __init__(
        self,
        *,
        supabase_url: str | None = None,
        secret_key: str | None = None,
        bucket: str | None = None,
    ) -> None:
        settings = get_settings()
        self.supabase_url = (supabase_url or settings.supabase_url).rstrip("/")
        self.secret_key = secret_key or settings.resolved_supabase_storage_key
        self.bucket = bucket or settings.supabase_documents_bucket

    def _headers(self) -> dict[str, str]:
        if not self.supabase_url or not self.secret_key:
            raise StorageOperationError("Document storage is not configured")
        return {
            "Authorization": f"Bearer {self.secret_key}",
            "apikey": self.secret_key,
            "Content-Type": "application/json",
        }

    @property
    def _storage_url(self) -> str:
        return f"{self.supabase_url}/storage/v1"

    async def create_signed_upload(self, path: str) -> SignedUpload:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    f"{self._storage_url}/object/upload/sign/{self.bucket}/{path}",
                    json={},
                    headers={**self._headers(), "x-upsert": "false"},
                )
        except Exception as exc:
            raise StorageOperationError("Could not create signed upload") from exc

        if response.status_code >= 400:
            raise StorageOperationError("Could not create signed upload")

        data = response.json()
        token = data.get("token")
        signed_url = data.get("signedUrl") or data.get("signedURL") or data.get("url")
        if not token:
            raise StorageOperationError("Signed upload token was not returned")
        return SignedUpload(path=path, token=str(token), signed_url=signed_url)

    async def get_object_info(self, path: str) -> StorageObjectInfo:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    f"{self._storage_url}/object/info/{self.bucket}/{path}",
                    headers=self._headers(),
                )
        except Exception as exc:
            raise StorageOperationError("Could not inspect stored object") from exc

        if response.status_code == 404:
            raise StorageObjectNotFoundError()
        if response.status_code >= 400:
            raise StorageOperationError("Could not inspect stored object")

        return self._parse_object_info(response.json())

    async def create_signed_download(self, path: str, expires_in: int) -> SignedDownload:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    f"{self._storage_url}/object/sign/{self.bucket}/{path}",
                    json={"expiresIn": expires_in},
                    headers=self._headers(),
                )
        except Exception as exc:
            raise StorageOperationError("Could not create signed download") from exc

        if response.status_code >= 400:
            raise StorageOperationError("Could not create signed download")

        data = response.json()
        signed_path = data.get("signedURL") or data.get("signedUrl")
        if not signed_path:
            raise StorageOperationError("Signed download URL was not returned")
        signed_url = str(signed_path)
        if signed_url.startswith("/"):
            signed_url = f"{self._storage_url}{signed_url}"
        return SignedDownload(signed_url=signed_url, expires_in=expires_in)

    async def delete_object(self, path: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.request(
                    "DELETE",
                    f"{self._storage_url}/object/{self.bucket}",
                    json={"prefixes": [path]},
                    headers=self._headers(),
                )
        except Exception as exc:
            raise StorageOperationError("Could not delete stored object") from exc

        if response.status_code in {200, 404}:
            return
        raise StorageOperationError("Could not delete stored object")

    async def download_object_to_temp(
        self,
        path: str,
        *,
        max_size_bytes: int,
        temp_directory: str | None = None,
    ) -> DownloadedObject:
        temp_file = tempfile.NamedTemporaryFile(
            mode="wb",
            prefix="contextdesk-document-",
            suffix=".tmp",
            dir=temp_directory or None,
            delete=False,
        )
        temp_path = Path(temp_file.name)
        size = 0

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                async with client.stream(
                    "GET",
                    f"{self._storage_url}/object/authenticated/{self.bucket}/{path}",
                    headers=self._headers(),
                ) as response:
                    if response.status_code == 404:
                        raise StorageObjectNotFoundError()
                    if response.status_code >= 400:
                        raise StorageDownloadError()

                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > max_size_bytes:
                            raise StorageDownloadError(
                                "Stored object exceeds configured size limit"
                            )
                        temp_file.write(chunk)
            temp_file.close()
        except Exception:
            temp_file.close()
            temp_path.unlink(missing_ok=True)
            raise

        if size <= 0:
            temp_path.unlink(missing_ok=True)
            raise StorageDownloadError("Stored object is empty")
        return DownloadedObject(path=temp_path, size_bytes=size)

    @staticmethod
    def _parse_object_info(data: dict[str, Any]) -> StorageObjectInfo:
        raw_metadata = data.get("metadata")
        metadata: dict[str, Any] = raw_metadata if isinstance(raw_metadata, dict) else {}
        size = data.get("size") or metadata.get("size") or metadata.get("contentLength")
        mime_type = data.get("mimetype") or data.get("mime_type") or metadata.get("mimetype")
        return StorageObjectInfo(
            size_bytes=int(size) if size is not None else None,
            mime_type=str(mime_type) if mime_type else None,
        )
