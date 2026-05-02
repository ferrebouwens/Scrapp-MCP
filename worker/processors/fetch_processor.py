"""
Lucidient Research MCP v1.0 - Fetch Processor

Handles single fetch jobs from the worker queue.
"""

from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "mcp"))

from typing import Any

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

from models.database import Job, JobItem, ItemType, async_session_factory
from services.queue import QueueService
from services.storage import StorageService

queue = QueueService()
storage = StorageService()


async def run_fetch(job_id: str, config: dict[str, Any]) -> None:
    """Execute a single fetch job."""
    url = config.get("url", "")
    namespace = config.get("namespace", "default")
    
    browser_cfg = BrowserConfig(
        headless=True,
    )
    cc = CrawlerRunConfig()
    
    async with AsyncWebCrawler(config=browser_cfg) as crawler:
        result = await crawler.arun(url, config=cc)
        
        # Store to MinIO
        prefix = f"{namespace}/{job_id}"
        
        if result.html:
            html_path = f"{prefix}/raw/pages/page.html"
            await storage.put_object(
                html_path,
                result.html.encode("utf-8"),
                content_type="text/html",
            )
        
        if result.markdown:
            md_path = f"{prefix}/processed/pages/page.md"
            await storage.put_object(
                md_path,
                result.markdown.encode("utf-8"),
                content_type="text/markdown",
            )
            
            # Create job item
            async with async_session_factory() as session:
                from sqlalchemy import select
                job_result = await session.execute(
                    select(Job).where(Job.id == __import__("uuid").UUID(job_id))
                )
                job = job_result.scalar_one()
                
                job_item = JobItem(
                    job_id=__import__("uuid").UUID(job_id),
                    item_type=ItemType.MARKDOWN,
                    source_url=url,
                    source_file=md_path,
                    word_count=len(result.markdown.split()),
                )
                session.add(job_item)
                job.pages_done = 1
                job.bytes_processed = len(result.html.encode("utf-8")) if result.html else 0
                job.bytes_storage = len(result.markdown.encode("utf-8")) if result.markdown else 0
                await session.commit()
