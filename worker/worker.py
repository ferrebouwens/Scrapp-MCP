"""
Lucidient Research MCP v1.0 - Main Worker

BLPOP loop: claims jobs, dispatches to processors, updates Postgres,
publishes events to Redis Pub/Sub.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import uuid
from datetime import datetime
from typing import Any, Optional

# Add parent to path for shared imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "mcp"))

from models.database import Job, JobStatus, async_session_factory
from services.queue import QueueService
from services.storage import StorageService

from processors.crawl_processor import run_crawl
from processors.fetch_processor import run_fetch

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

WORKER_POLL_INTERVAL = int(os.environ.get("WORKER_POLL_INTERVAL", "5"))
WORKER_MAX_JOBS_CONCURRENT = int(os.environ.get("WORKER_MAX_JOBS_CONCURRENT", "1"))
WORKER_MEMORY_LIMIT_MB = int(os.environ.get("WORKER_MEMORY_LIMIT_MB", "2048"))

# ---------------------------------------------------------------------------
# Worker State
# ---------------------------------------------------------------------------

worker_id = str(uuid.uuid4())[:8]
queue = QueueService()
storage = StorageService()
shutdown_event = asyncio.Event()

# ---------------------------------------------------------------------------
# Signal Handling
# ---------------------------------------------------------------------------

def handle_signal(signum: int, frame: Any) -> None:
    print(f"[Worker {worker_id}] Received signal {signum}, initiating graceful shutdown...")
    shutdown_event.set()

signal.signal(signal.SIGTERM, handle_signal)
signal.signal(signal.SIGINT, handle_signal)

# ---------------------------------------------------------------------------
# Job Execution
# ---------------------------------------------------------------------------

async def execute_job(job_id: str, config: dict[str, Any]) -> None:
    """Execute a single job based on its type."""
    job_type = config.get("job_type", "")
    
    try:
        if job_type == "crawl":
            await run_crawl(job_id, config)
        elif job_type == "fetch":
            await run_fetch(job_id, config)
        elif job_type == "browser_session":
            # TODO: Implement browser session processing
            pass
        elif job_type == "embed":
            # TODO: Implement embedding processing
            pass
        else:
            raise ValueError(f"Unknown job type: {job_type}")
    except Exception as e:
        raise


async def process_job(job_id: str) -> None:
    """Process a single job: claim, execute, update."""
    print(f"[Worker {worker_id}] Processing job {job_id}")
    
    async with async_session_factory() as session:
        # Load job config
        from sqlalchemy import select
        result = await session.execute(
            select(Job).where(Job.id == uuid.UUID(job_id))
        )
        job = result.scalar_one_or_none()
        
        if job is None:
            print(f"[Worker {worker_id}] Job {job_id} not found")
            return
        
        config = job.config or {}
        config["job_type"] = job.job_type.value
        config["namespace"] = job.namespace
        config["job_id"] = job_id
        
        # Claim job
        await queue.claim_job(job_id, worker_id)
        
        # Update status to running
        job.status = JobStatus.RUNNING
        job.started_at = datetime.utcnow()
        job.last_updated = datetime.utcnow()
        await session.commit()
        
        try:
            # Execute
            await execute_job(job_id, config)
            
            # Mark completed
            job.status = JobStatus.COMPLETED
            job.completed_at = datetime.utcnow()
            job.last_updated = datetime.utcnow()
            await session.commit()
            
            # Publish event
            await queue.publish_event(
                f"mcp:events:{job.namespace}",
                {"event": "job_complete", "job_id": job_id, "status": "completed"},
            )
            
            print(f"[Worker {worker_id}] Job {job_id} completed")
            
        except Exception as e:
            # Mark failed
            job.status = JobStatus.FAILED
            job.last_updated = datetime.utcnow()
            error_entry = {"time": datetime.utcnow().isoformat(), "error": str(e)}
            if job.error_log is None:
                job.error_log = []
            job.error_log.append(error_entry)
            await session.commit()
            
            # Publish failure
            await queue.publish_event(
                f"mcp:events:{job.namespace}",
                {"event": "job_failed", "job_id": job_id, "error": str(e)},
            )
            
            # Push to failed queue
            await queue.fail_job(job_id)
            
            print(f"[Worker {worker_id}] Job {job_id} failed: {e}")
            
        finally:
            # Release claim
            await queue.release_job(job_id)


# ---------------------------------------------------------------------------
# Main Loop
# ---------------------------------------------------------------------------

async def main() -> None:
    """Main worker loop."""
    print(f"[Worker {worker_id}] Starting up...")
    print(f"[Worker {worker_id}] Poll interval: {WORKER_POLL_INTERVAL}s")
    print(f"[Worker {worker_id}] Max concurrent jobs: {WORKER_MAX_JOBS_CONCURRENT}")
    
    # Track active jobs
    active_jobs: set[asyncio.Task] = set()
    
    while not shutdown_event.is_set():
        # Clean up completed tasks
        done = {t for t in active_jobs if t.done()}
        active_jobs -= done
        for t in done:
            try:
                await t
            except Exception as e:
                print(f"[Worker {worker_id}] Job task error: {e}")
        
        # Check if we can take more jobs
        if len(active_jobs) >= WORKER_MAX_JOBS_CONCURRENT:
            await asyncio.sleep(0.1)
            continue
        
        # Try to get a job from the queue
        try:
            job_id = await queue.dequeue_job(timeout=WORKER_POLL_INTERVAL)
        except Exception as e:
            print(f"[Worker {worker_id}] Queue error: {e}")
            await asyncio.sleep(WORKER_POLL_INTERVAL)
            continue
        
        if job_id is None:
            # No job available
            continue
        
        # Start processing
        task = asyncio.create_task(process_job(job_id))
        active_jobs.add(task)
    
    # Graceful shutdown: wait for active jobs
    print(f"[Worker {worker_id}] Waiting for {len(active_jobs)} active jobs to complete...")
    if active_jobs:
        await asyncio.gather(*active_jobs, return_exceptions=True)
    
    await queue.disconnect()
    print(f"[Worker {worker_id}] Shutdown complete.")


if __name__ == "__main__":
    asyncio.run(main())
