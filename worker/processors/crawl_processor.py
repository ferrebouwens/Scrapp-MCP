"""
Lucidient Research MCP v1.0 - Crawl Processor

Uses crawl4ai AsyncWebCrawler with streaming writes to MinIO.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, Optional

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "mcp"))

from models.database import Job, JobItem, ItemType, async_session_factory
from services.queue import QueueService
from services.storage import StorageService

queue = QueueService()
storage = StorageService()


async def run_crawl(job_id: str, config: dict[str, Any]) -> None:
    """Run a crawl job with streaming writes."""
    namespace = config.get("namespace", "default")
    seeds = config.get("seeds", [])
    crawl_config = config.get("config", {})
    max_pages = crawl_config.get("max_pages", 0)  # 0 = unlimited
    max_depth = crawl_config.get("max_depth", 2)
    
    # Build browser config
    browser_cfg = crawl_config.get("browser_config", {})
    bc = BrowserConfig(
        headless=browser_cfg.get("headless", True),
        browser_type=browser_cfg.get("browser_type", "chromium"),
        viewport_width=browser_cfg.get("viewport_width", 1280),
        viewport_height=browser_cfg.get("viewport_height", 720),
        user_agent=browser_cfg.get("user_agent"),
        extra_headers=browser_cfg.get("extra_headers", {}),
        proxy=browser_cfg.get("proxy"),
    )
    
    # Build crawl config
    cc = CrawlerRunConfig(
        word_count_threshold=crawl_config.get("word_count_threshold", 5),
        light_mode=crawl_config.get("light_mode", False),
        text_mode=crawl_config.get("text_mode", False),
        cache_mode=crawl_config.get("cache_mode", "enabled"),
        wait_for_timeout=crawl_config.get("wait_for_timeout", 5000),
        js_code=crawl_config.get("js_code_before"),
    )
    
    pages_done = 0
    bytes_processed = 0
    bytes_storage = 0
    errors_count = 0
    
    async with AsyncWebCrawler(config=bc) as crawler:
        # Use a simple queue for BFS
        urls_to_crawl = [(url, 0) for url in seeds]
        crawled_urls = set()
        
        while urls_to_crawl:
            # Check for cancellation
            async with async_session_factory() as session:
                from sqlalchemy import select
                result = await session.execute(
                    select(Job).where(Job.id == uuid.UUID(job_id))
                )
                job = result.scalar_one_or_none()
                if job and job.status.value == "cancelled":
                    print(f"[CrawlProcessor] Job {job_id} cancelled, stopping")
                    break
            
            # Check page limit
            if max_pages > 0 and pages_done >= max_pages:
                print(f"[CrawlProcessor] Job {job_id} reached max_pages={max_pages}")
                break
            
            url, depth = urls_to_crawl.pop(0)
            
            if url in crawled_urls or depth > max_depth:
                continue
            
            crawled_urls.add(url)
            
            try:
                result = await crawler.arun(url, config=cc)
                pages_done += 1
                
                # Calculate sizes
                html_bytes = len(result.html.encode("utf-8")) if result.html else 0
                md_bytes = len(result.markdown.encode("utf-8")) if result.markdown else 0
                bytes_processed += html_bytes + md_bytes
                
                # Build MinIO prefix
                prefix = f"{namespace}/{job_id}"
                page_uuid = str(uuid.uuid4())
                
                # Write raw HTML to MinIO
                if result.html:
                    html_path = f"{prefix}/raw/pages/{page_uuid}.html"
                    await storage.put_object(
                        html_path,
                        result.html.encode("utf-8"),
                        content_type="text/html",
                    )
                    bytes_storage += html_bytes
                
                # Write markdown to MinIO
                if result.markdown:
                    md_path = f"{prefix}/processed/pages/{page_uuid}.md"
                    await storage.put_object(
                        md_path,
                        result.markdown.encode("utf-8"),
                        content_type="text/markdown",
                    )
                    bytes_storage += md_bytes
                
                # Write links to MinIO
                if result.links:
                    links_data = {
                        "internal": result.links.get("internal", []),
                        "external": result.links.get("external", []),
                    }
                    links_path = f"{prefix}/processed/pages/{page_uuid}_links.json"
                    await storage.put_object(
                        links_path,
                        json.dumps(links_data).encode("utf-8"),
                        content_type="application/json",
                    )
                
                # Create job item in database
                async with async_session_factory() as session:
                    job_item = JobItem(
                        job_id=uuid.UUID(job_id),
                        item_type=ItemType.MARKDOWN,
                        source_url=url,
                        source_file=md_path if result.markdown else None,
                        word_count=len(result.markdown.split()) if result.markdown else 0,
                    )
                    session.add(job_item)
                    await session.commit()
                
                # Update progress in Redis
                await queue.update_progress(
                    job_id,
                    pages_done=pages_done,
                    bytes_processed=bytes_processed,
                    bytes_storage=bytes_storage,
                    errors_count=errors_count,
                    status="running",
                )
                
                # Update progress in Postgres
                async with async_session_factory() as session:
                    from sqlalchemy import select
                    result = await session.execute(
                        select(Job).where(Job.id == uuid.UUID(job_id))
                    )
                    job = result.scalar_one()
                    job.pages_done = pages_done
                    job.bytes_processed = bytes_processed
                    job.bytes_storage = bytes_storage
                    job.errors_count = errors_count
                    await session.commit()
                
                # Add discovered URLs to queue
                if depth < max_depth and result.links:
                    for link in result.links.get("internal", []):
                        if link not in crawled_urls:
                            urls_to_crawl.append((link, depth + 1))
                
                # IMPORTANT: Flush from memory
                del result.html
                del result.markdown
                if hasattr(result, "links"):
                    del result.links
                
            except Exception as e:
                errors_count += 1
                print(f"[CrawlProcessor] Error crawling {url}: {e}")
                # Log error but continue
                async with async_session_factory() as session:
                    from sqlalchemy import select
                    result = await session.execute(
                        select(Job).where(Job.id == uuid.UUID(job_id))
                    )
                    job = result.scalar_one()
                    if job.error_log is None:
                        job.error_log = []
                    job.error_log.append({
                        "url": url,
                        "error": str(e),
                    })
                    await session.commit()
                
                # Update error count in Redis
                await queue.update_progress(
                    job_id,
                    pages_done=pages_done,
                    errors_count=errors_count,
                    status="running",
                )
                continue
    
    print(f"[CrawlProcessor] Job {job_id} finished. Pages: {pages_done}, Errors: {errors_count}")
