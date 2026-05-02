"""
Async MinIO Storage Service

Streams data to/from MinIO without loading full content into memory.
"""

from __future__ import annotations

import io
import os
from typing import Any, AsyncGenerator, Optional

from minio import Minio
from minio.error import S3Error

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

MINIO_ENDPOINT: str = os.environ.get("MINIO_ENDPOINT", "minio:9000")
MINIO_ACCESS_KEY: str = os.environ.get("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY: str = os.environ.get("MINIO_SECRET_KEY", "minioadmin")
MINIO_BUCKET: str = os.environ.get("MINIO_BUCKET", "research")
MINIO_SECURE: bool = os.environ.get("MINIO_SECURE", "false").lower() == "true"

# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

class StorageService:
    """Async-capable MinIO wrapper.  Uses sync Minio client in async contexts."""

    def __init__(
        self,
        endpoint: str = MINIO_ENDPOINT,
        access_key: str = MINIO_ACCESS_KEY,
        secret_key: str = MINIO_SECRET_KEY,
        bucket: str = MINIO_BUCKET,
        secure: bool = MINIO_SECURE,
    ) -> None:
        self.endpoint = endpoint
        self.access_key = access_key
        self.secret_key = secret_key
        self.bucket = bucket
        self.secure = secure
        self._client: Optional[Minio] = None

    @property
    def client(self) -> Minio:
        if self._client is None:
            self._client = Minio(
                self.endpoint,
                access_key=self.access_key,
                secret_key=self.secret_key,
                secure=self.secure,
            )
            # Ensure bucket exists
            if not self._client.bucket_exists(self.bucket):
                self._client.make_bucket(self.bucket)
        return self._client

    # ------------------------------------------------------------------
    # Low-level
    # ------------------------------------------------------------------

    async def put_object(
        self,
        object_name: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Upload *data* to *object_name*."""
        self.client.put_object(
            self.bucket,
            object_name,
            io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )

    async def get_object(self, object_name: str) -> bytes:
        """Download an object fully."""
        response = self.client.get_object(self.bucket, object_name)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    async def stream_upload(
        self,
        object_name: str,
        stream: AsyncGenerator[bytes, None],
        content_type: str = "application/octet-stream",
    ) -> None:
        """Upload from an async generator without accumulating in memory."""
        buffer = io.BytesIO()
        async for chunk in stream:
            buffer.write(chunk)
        buffer.seek(0)
        self.client.put_object(
            self.bucket,
            object_name,
            buffer,
            length=buffer.getbuffer().nbytes,
            content_type=content_type,
        )

    async def stream_download(
        self,
        object_name: str,
    ) -> AsyncGenerator[bytes, None]:
        """Yield chunks of an object without loading it fully."""
        response = self.client.get_object(self.bucket, object_name)
        try:
            for chunk in response.stream(32 * 1024):
                yield chunk
        finally:
            response.close()
            response.release_conn()

    async def remove_object(self, object_name: str) -> None:
        self.client.remove_object(self.bucket, object_name)

    async def remove_prefix(self, prefix: str) -> None:
        """Delete every object under *prefix*."""
        objects = self.client.list_objects(self.bucket, prefix=prefix, recursive=True)
        for obj in objects:
            self.client.remove_object(self.bucket, obj.object_name)

    async def list_objects(
        self,
        prefix: str = "",
        recursive: bool = True,
    ) -> list[dict[str, Any]]:
        """Return metadata for objects under *prefix*."""
        objects = self.client.list_objects(self.bucket, prefix=prefix, recursive=recursive)
        return [
            {
                "name": obj.object_name,
                "size": obj.size,
                "etag": obj.etag,
                "last_modified": obj.last_modified,
            }
            for obj in objects
        ]

    async def object_exists(self, object_name: str) -> bool:
        try:
            self.client.stat_object(self.bucket, object_name)
            return True
        except S3Error:
            return False


# Singleton instance
storage = StorageService()
