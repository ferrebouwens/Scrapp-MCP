"""
Lucidient Research MCP v1.0 - Tool Router

Exposes all 22 tools for import by server.py.
"""

from tools.browser import (
    browser_close,
    browser_extract,
    browser_interact,
    browser_navigate,
    browser_screenshot,
    browser_session_create,
)
from tools.crawl import (
    cancel_job,
    delete_job,
    job_results,
    job_status,
    start_crawl_job,
)
from tools.extract import (
    convert_document,
    extract_entities,
    extract_structured,
)
from tools.fetch import fetch_page
from tools.manage import health_check, get_storage_stats, list_jobs
from tools.rag import embed_job, get_chunk, query_index, rag_query

__all__ = [
    # Fetch
    "fetch_page",
    # Crawl
    "start_crawl_job",
    "job_status",
    "job_results",
    "cancel_job",
    "delete_job",
    # Browser
    "browser_session_create",
    "browser_navigate",
    "browser_interact",
    "browser_extract",
    "browser_screenshot",
    "browser_close",
    # Extract
    "extract_structured",
    "extract_entities",
    "convert_document",
    # RAG
    "embed_job",
    "query_index",
    "get_chunk",
    "rag_query",
    # Manage
    "list_jobs",
    "get_storage_stats",
    "health_check",
]
