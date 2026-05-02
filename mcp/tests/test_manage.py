"""Tests for manage.py tools"""

import os

# Override env vars for local testing (services mapped to localhost)
os.environ.setdefault("POSTGRES_URL", "postgresql://postgres:postgres@localhost:5433/mcp")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379")
os.environ.setdefault("MINIO_ENDPOINT", "localhost:9000")
os.environ.setdefault("CHROMA_HOST", "localhost")
os.environ.setdefault("OLLAMA_HOST", "http://localhost:11434")

import pytest
from models.schemas import ListJobsInput, GetStorageStatsInput
from tools.manage import list_jobs, get_storage_stats, health_check


@pytest.mark.asyncio
async def test_health_check():
    result = await health_check()
    # HealthCheckOutput doesn't have 'success' field per spec
    assert result.status in ("healthy", "degraded")
    assert "postgres" in result.services
    assert "redis" in result.services


@pytest.mark.asyncio
async def test_list_jobs_empty():
    result = await list_jobs(ListJobsInput(namespace="test_empty_namespace"))
    assert result.jobs == []
    assert result.total == 0


@pytest.mark.asyncio
async def test_get_storage_stats():
    result = await get_storage_stats(GetStorageStatsInput(namespace="default"))
    assert result.total_jobs >= 0
    assert result.total_bytes >= 0
