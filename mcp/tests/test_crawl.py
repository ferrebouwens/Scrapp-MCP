"""Tests for crawl.py tools"""

import os

# Override env vars for local testing
os.environ.setdefault("POSTGRES_URL", "postgresql://postgres:postgres@localhost:5433/mcp")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379")

import pytest
from models.schemas import StartCrawlJobInput, JobStatusInput, CancelJobInput
from tools.crawl import start_crawl_job, job_status, cancel_job


@pytest.mark.asyncio
async def test_start_crawl_job():
    input_data = StartCrawlJobInput(
        namespace="test_crawl",
        seeds=["https://example.com"],
    )
    result = await start_crawl_job(input_data)
    assert result.success is True
    assert result.job_id != ""
    assert result.status == "queued"
    assert result.namespace == "test_crawl"


@pytest.mark.asyncio
async def test_job_status():
    # First create a job
    input_data = StartCrawlJobInput(
        namespace="test_status",
        seeds=["https://example.com"],
    )
    job_result = await start_crawl_job(input_data)
    
    result = await job_status(JobStatusInput(job_id=job_result.job_id))
    assert result.success is True
    assert result.job_id == job_result.job_id
    assert result.status in ("pending", "queued", "running", "completed", "failed", "cancelled")


@pytest.mark.asyncio
async def test_cancel_job():
    # First create a job
    input_data = StartCrawlJobInput(
        namespace="test_cancel",
        seeds=["https://example.com"],
    )
    job_result = await start_crawl_job(input_data)
    
    result = await cancel_job(CancelJobInput(job_id=job_result.job_id))
    assert result.success is True
    assert result.status == "cancelled"
