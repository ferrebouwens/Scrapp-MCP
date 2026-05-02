"""
Lucidient Research MCP v1.0 - Fetch Tool

fetch_page - synchronous single-page fetch
"""

from __future__ import annotations

import base64
import time
import uuid
from datetime import datetime
from typing import Any, Optional

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

from models.schemas import (
    FetchPageData,
    FetchPageInput,
    FetchPageMetadata,
    FetchPageOutput,
    FetchPageStorage,
)
from services.storage import storage
from models.database import Job, async_session_factory
from sqlalchemy import select


MAX_INLINE_SIZE = 50 * 1024  # 50KB


async def fetch_page(input_data: FetchPageInput) -> FetchPageOutput:
    """Fetch a single page. Returns data directly if <50KB, else stores to MinIO."""
    start_time = time.time()
    
    # Handle None user_agent - BrowserConfig requires a string
    user_agent = input_data.browser_config.user_agent
    if user_agent is None:
        user_agent = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/116.0.0.0 Safari/537.36"
    
    browser_config = BrowserConfig(
        headless=input_data.browser_config.headless,
        browser_type=input_data.browser_config.browser_type,
        viewport_width=input_data.browser_config.viewport_width,
        viewport_height=input_data.browser_config.viewport_height,
        user_agent=user_agent,
        headers=input_data.browser_config.extra_headers,
        proxy=input_data.browser_config.proxy,
    )
    
    crawl_config = CrawlerRunConfig(
        wait_for=input_data.crawl_config.wait_for_selector,
        page_timeout=input_data.crawl_config.wait_for_timeout,
        js_code=input_data.crawl_config.js_code,
        word_count_threshold=input_data.crawl_config.word_count_threshold,
        only_text=input_data.crawl_config.text_mode,
        cache_mode=input_data.crawl_config.cache_mode,
    )
    
    async with AsyncWebCrawler(config=browser_config) as crawler:
        result = await crawler.arun(input_data.url, config=crawl_config)
    
    fetch_time_ms = int((time.time() - start_time) * 1000)
    
    # Build data object
    # Links may be dicts with 'href' keys or plain strings
    raw_links = []
    if result.links:
        for link_list in (result.links.get("internal", []), result.links.get("external", [])):
            for link in link_list:
                if isinstance(link, dict):
                    raw_links.append(link.get("href", ""))
                elif isinstance(link, str):
                    raw_links.append(link)
    
    data = FetchPageData(
        url=input_data.url,
        title=result.metadata.get("title", "") if result.metadata else "",
        markdown=result.markdown or "",
        html_length=len(result.html) if result.html else 0,
        links=raw_links,
    )
    
    # Handle screenshot if requested
    if "screenshot" in input_data.output_formats and result.screenshot:
        data.screenshot_base64 = base64.b64encode(result.screenshot).decode("utf-8")
    
    word_count = len(data.markdown.split())
    
    # Determine if we need to store to MinIO
    storage_info = FetchPageStorage()
    markdown_to_return = data.markdown
    
    if input_data.storage.store_processed and len(data.markdown.encode("utf-8")) > MAX_INLINE_SIZE:
        # Store to MinIO
        prefix = f"{input_data.namespace}/quick_fetches/{uuid.uuid4()}/"
        object_name = f"{prefix}page.md"
        await storage.put_object(
            object_name,
            data.markdown.encode("utf-8"),
            content_type="text/markdown",
        )
        storage_info = FetchPageStorage(
            bucket=storage.bucket,
            prefix=prefix,
        )
        # Truncate for return
        markdown_to_return = data.markdown[:50000]
        data.markdown = markdown_to_return
    
    # Handle TTL
    if input_data.storage.ttl_seconds > 0 and storage_info.prefix:
        # TODO: Implement TTL cleanup via background janitor
        pass
    
    metadata = FetchPageMetadata(
        fetch_time_ms=fetch_time_ms,
        word_count=word_count,
        timestamp=datetime.utcnow().isoformat(),
    )
    
    return FetchPageOutput(
        success=True,
        data=data,
        storage=storage_info,
        metadata=metadata,
    )
