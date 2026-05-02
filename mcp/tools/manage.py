"""
Lucidient Research MCP v1.0 - Management Tools

list_jobs, get_storage_stats, health_check
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from models.schemas import (
    GetStorageStatsInput,
    GetStorageStatsOutput,
    HealthCheckOutput,
    JobSummary,
    ListJobsInput,
    ListJobsOutput,
)
from services.chroma_client import chroma
from services.queue import queue
from models.database import (
    Job,
    Namespace,
    async_session_factory,
)
from sqlalchemy import func, select


async def list_jobs(input_data: ListJobsInput) -> ListJobsOutput:
    """List jobs with filtering, sorting, and pagination."""
    async with async_session_factory() as session:
        query = select(Job)
        
        if input_data.namespace:
            query = query.where(Job.namespace == input_data.namespace)
        if input_data.status:
            query = query.where(Job.status == input_data.status)
        if input_data.job_type:
            query = query.where(Job.job_type == input_data.job_type)
        
        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total = await session.scalar(count_query) or 0
        
        # Sort
        sort_col = getattr(Job, input_data.sort_by, Job.created_at)
        if input_data.sort_order == "asc":
            query = query.order_by(sort_col.asc())
        else:
            query = query.order_by(sort_col.desc())
        
        # Paginate
        query = query.offset(input_data.offset).limit(input_data.limit)
        result = await session.execute(query)
        jobs = result.scalars().all()
        
        job_summaries = [
            JobSummary(
                job_id=str(job.id),
                namespace=job.namespace,
                job_type=job.job_type.value,
                status=job.status.value,
                pages_target=job.pages_target,
                pages_done=job.pages_done,
                created_at=job.created_at.isoformat() if job.created_at else "",
                completed_at=job.completed_at.isoformat() if job.completed_at else None,
            )
            for job in jobs
        ]
        
        return ListJobsOutput(
            total=total,
            offset=input_data.offset,
            limit=input_data.limit,
            jobs=job_summaries,
        )


async def get_storage_stats(input_data: GetStorageStatsInput) -> GetStorageStatsOutput:
    """Get storage statistics for a namespace or globally."""
    async with async_session_factory() as session:
        query = select(
            func.count(Job.id).label("total_jobs"),
            func.coalesce(func.sum(Job.bytes_storage), 0).label("total_bytes"),
            func.coalesce(func.sum(Job.chunks_count), 0).label("total_chunks"),
            func.min(Job.created_at).label("oldest_job"),
        )
        
        if input_data.namespace:
            query = query.where(Job.namespace == input_data.namespace)
        
        result = await session.execute(query)
        row = result.one()
        
        # Jobs by type
        type_query = select(Job.job_type, func.count(Job.id)).group_by(Job.job_type)
        if input_data.namespace:
            type_query = type_query.where(Job.namespace == input_data.namespace)
        type_result = await session.execute(type_query)
        jobs_by_type = {r[0].value: r[1] for r in type_result.all()}
        
        return GetStorageStatsOutput(
            namespace=input_data.namespace or "all",
            total_jobs=row.total_jobs or 0,
            total_bytes=row.total_bytes or 0,
            total_chunks=row.total_chunks or 0,
            jobs_by_type=jobs_by_type,
            oldest_job=row.oldest_job.isoformat() if row.oldest_job else None,
        )


async def health_check() -> HealthCheckOutput:
    """Check health of all downstream services."""
    services_status = {}
    degraded = False
    
    # Check Postgres
    try:
        async with async_session_factory() as session:
            await session.execute(select(1))
        services_status["postgres"] = "ok"
    except Exception:
        services_status["postgres"] = "down"
        degraded = True
    
    # Check Redis
    try:
        redis_ok = await queue.ping()
        services_status["redis"] = "ok" if redis_ok else "down"
        if not redis_ok:
            degraded = True
    except Exception:
        services_status["redis"] = "down"
        degraded = True
    
    # Check MinIO
    try:
        from services.storage import storage
        # Just check if client can be created
        _ = storage.client
        services_status["minio"] = "ok"
    except Exception:
        services_status["minio"] = "down"
        degraded = True
    
    # Check Chroma
    try:
        _ = chroma.client
        services_status["chroma"] = "ok"
    except Exception:
        services_status["chroma"] = "down"
        degraded = True
    
    # Check Ollama
    try:
        from services.embedder import embedder
        ollama_ok = await embedder.health_check()
        services_status["ollama"] = "ok" if ollama_ok else "down"
        if not ollama_ok:
            degraded = True
    except Exception:
        services_status["ollama"] = "down"
        degraded = True
    
    # Queue depth and workers
    try:
        queue_depth = await queue.queue_depth()
        workers_active = await queue.running_count()
    except Exception:
        queue_depth = 0
        workers_active = 0
    
    return HealthCheckOutput(
        status="degraded" if degraded else "healthy",
        services=services_status,
        workers_active=workers_active,
        queue_depth=queue_depth,
        storage_pressure=False,
    )
