"""
Async Redis Queue Service

Wraps Redis for job queuing, progress tracking, and pub/sub.
"""

from __future__ import annotations

import json
import os
from typing import Any, Optional

import redis.asyncio as aioredis

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

REDIS_URL: str = os.environ.get("REDIS_URL", "redis://redis:6379")
REDIS_QUEUE_KEY: str = os.environ.get("REDIS_QUEUE_KEY", "mcp:queue:pending")

# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

class QueueService:
    """Async Redis wrapper for job queue operations."""

    def __init__(self, url: str = REDIS_URL) -> None:
        self.url = url
        self._redis: Optional[aioredis.Redis] = None

    async def connect(self) -> aioredis.Redis:
        if self._redis is None:
            self._redis = aioredis.from_url(self.url, decode_responses=True)
        return self._redis

    async def disconnect(self) -> None:
        if self._redis is not None:
            await self._redis.close()
            self._redis = None

    # ------------------------------------------------------------------
    # Job queue
    # ------------------------------------------------------------------

    async def enqueue_job(self, job_id: str) -> None:
        r = await self.connect()
        await r.lpush(REDIS_QUEUE_KEY, job_id)

    async def dequeue_job(self, timeout: int = 5) -> Optional[str]:
        r = await self.connect()
        result = await r.brpop(REDIS_QUEUE_KEY, timeout=timeout)
        if result is None:
            return None
        return result[1]  # result is (key, value)

    async def claim_job(self, job_id: str, worker_id: str) -> None:
        r = await self.connect()
        await r.hset("mcp:queue:running", job_id, worker_id)

    async def release_job(self, job_id: str) -> None:
        r = await self.connect()
        await r.hdel("mcp:queue:running", job_id)

    async def fail_job(self, job_id: str) -> None:
        r = await self.connect()
        await r.lpush("mcp:queue:failed", job_id)

    # ------------------------------------------------------------------
    # Progress
    # ------------------------------------------------------------------

    async def update_progress(
        self,
        job_id: str,
        pages_done: int = 0,
        bytes_processed: int = 0,
        bytes_storage: int = 0,
        errors_count: int = 0,
        status: str = "",
    ) -> None:
        r = await self.connect()
        data = {
            "pages_done": pages_done,
            "bytes": bytes_processed,
            "bytes_storage": bytes_storage,
            "errors": errors_count,
            "status": status,
        }
        await r.hset(f"mcp:job:{job_id}:progress", mapping=data)
        await r.expire(f"mcp:job:{job_id}:progress", 60 * 60 * 24 * 7)  # 7 days

    async def get_progress(self, job_id: str) -> dict[str, Any]:
        r = await self.connect()
        data = await r.hgetall(f"mcp:job:{job_id}:progress")
        return {
            "pages_done": int(data.get("pages_done", 0)),
            "bytes": int(data.get("bytes", 0)),
            "bytes_storage": int(data.get("bytes_storage", 0)),
            "errors": int(data.get("errors", 0)),
            "status": data.get("status", ""),
        }

    async def add_result(self, job_id: str, result: dict[str, Any]) -> None:
        r = await self.connect()
        await r.lpush(f"mcp:job:{job_id}:results", json.dumps(result))
        await r.expire(f"mcp:job:{job_id}:results", 60 * 60 * 24 * 7)

    # ------------------------------------------------------------------
    # Pub/Sub
    # ------------------------------------------------------------------

    async def publish_event(self, channel: str, message: dict[str, Any]) -> None:
        r = await self.connect()
        await r.publish(channel, json.dumps(message))

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------

    async def ping(self) -> bool:
        try:
            r = await self.connect()
            return await r.ping()
        except Exception:
            return False

    async def queue_depth(self) -> int:
        r = await self.connect()
        return await r.llen(REDIS_QUEUE_KEY)

    async def running_count(self) -> int:
        r = await self.connect()
        return await r.hlen("mcp:queue:running")


# Singleton instance
queue = QueueService()
