"""
Lucidient Research MCP v1.0 - Stream Writer Utilities

Helpers to stream-write to MinIO without loading full content.
"""

from __future__ import annotations

import io
from typing import AsyncGenerator

from services.storage import StorageService

storage = StorageService()


async def stream_bytes_to_minio(
    object_name: str,
    stream: AsyncGenerator[bytes, None],
    content_type: str = "application/octet-stream",
) -> int:
    """Stream bytes from an async generator directly to MinIO.
    
    Returns the total number of bytes written.
    """
    buffer = io.BytesIO()
    total = 0
    
    async for chunk in stream:
        buffer.write(chunk)
        total += len(chunk)
    
    buffer.seek(0)
    await storage.put_object(
        object_name,
        buffer.getvalue(),
        content_type=content_type,
    )
    
    return total


async def stream_text_to_minio(
    object_name: str,
    text_stream: AsyncGenerator[str, None],
    content_type: str = "text/plain",
) -> int:
    """Stream text from an async generator directly to MinIO.
    
    Returns the total number of bytes written.
    """
    buffer = io.BytesIO()
    total = 0
    
    async for text_chunk in text_stream:
        encoded = text_chunk.encode("utf-8")
        buffer.write(encoded)
        total += len(encoded)
    
    buffer.seek(0)
    await storage.put_object(
        object_name,
        buffer.getvalue(),
        content_type=content_type,
    )
    
    return total
