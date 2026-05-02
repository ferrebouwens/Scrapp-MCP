"""Tests for fetch.py tools"""

import os

# Override env vars for local testing
os.environ.setdefault("MINIO_ENDPOINT", "localhost:9000")

import pytest
from models.schemas import FetchPageInput
from tools.fetch import fetch_page


@pytest.mark.asyncio
async def test_fetch_page():
    input_data = FetchPageInput(url="https://example.com")
    result = await fetch_page(input_data)
    assert result.success is True
    assert result.data.url == "https://example.com"
    assert result.metadata.fetch_time_ms >= 0
    assert result.metadata.timestamp != ""
