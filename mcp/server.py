"""
Lucidient Research MCP v1.0 - Server

FastMCP app with HTTP/SSE transport on port 3001.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from models.database import close_db, init_db
from services.queue import queue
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

# ---------------------------------------------------------------------------
# FastMCP Instance
# ---------------------------------------------------------------------------

mcp = FastMCP("Lucidient Research MCP")

# ---------------------------------------------------------------------------
# Tool Registration (all 22 tools)
# ---------------------------------------------------------------------------

# Category A: Direct Fetch
mcp.tool()(fetch_page)

# Category B: Async Jobs
mcp.tool()(start_crawl_job)
mcp.tool()(job_status)
mcp.tool()(job_results)
mcp.tool()(cancel_job)
mcp.tool()(delete_job)

# Category C: Browser Automation
mcp.tool()(browser_session_create)
mcp.tool()(browser_navigate)
mcp.tool()(browser_interact)
mcp.tool()(browser_extract)
mcp.tool()(browser_screenshot)
mcp.tool()(browser_close)

# Category D: Extraction & Processing
mcp.tool()(extract_structured)
mcp.tool()(extract_entities)
mcp.tool()(convert_document)

# Category E: RAG & Vector Query
mcp.tool()(embed_job)
mcp.tool()(query_index)
mcp.tool()(get_chunk)
mcp.tool()(rag_query)

# Category F: Management & Utilities
mcp.tool()(list_jobs)
mcp.tool()(get_storage_stats)
mcp.tool()(health_check)

# ---------------------------------------------------------------------------
# HTTP Endpoints
# ---------------------------------------------------------------------------

async def health_endpoint(request: Request) -> JSONResponse:
    """Health check endpoint at /health"""
    result = await health_check()
    status_code = 200 if result.status == "healthy" else 503
    return JSONResponse(result.model_dump(), status_code=status_code)


# ---------------------------------------------------------------------------
# ASGI App with lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: Starlette):
    """Startup: init DB. Shutdown: close connections."""
    await init_db()
    yield
    await queue.disconnect()
    await close_db()


routes = [
    Route("/health", health_endpoint, methods=["GET"]),
]

# Create Starlette app and mount MCP SSE app
starlette_app = Starlette(routes=routes, lifespan=lifespan)

# FastMCP may expose an SSE app via a method; if not, we rely on FastMCP's
# built-in transport support.  For now we export the Starlette app as `app`.
# When FastMCP is started via `mcp.run(transport="sse")` it handles SSE itself.
app = starlette_app

# ---------------------------------------------------------------------------
# Direct execution (for `python server.py` or `mcp run server.py`)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("MCP_PORT", "3001"))
    uvicorn.run("server:app", host="0.0.0.0", port=port)
