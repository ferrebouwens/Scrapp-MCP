"""
Lucidient Research MCP v1.0 - Crawl Tools

start_crawl_job, job_status, job_results, cancel_job, delete_job
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any, List, Optional

from models.schemas import (
    CancelJobInput,
    CancelJobOutput,
    DeleteJobInput,
    DeleteJobOutput,
    JobProgress,
    JobResultItem,
    JobResultsInput,
    JobResultsOutput,
    JobStatusInput,
    JobStatusOutput,
    JobStorage,
    JobTiming,
    StartCrawlJobInput,
    StartCrawlJobOutput,
)
from models.database import Job, JobItem, JobStatus, JobType, Namespace, async_session_factory
from services.queue import queue
from services.storage import storage
from sqlalchemy import delete, func, select


async def start_crawl_job(input_data: StartCrawlJobInput) -> StartCrawlJobOutput:
    """Queue a large-scale crawl. Returns immediately."""
    async with async_session_factory() as session:
        # Ensure namespace exists
        ns_result = await session.execute(
            select(Namespace).where(Namespace.name == input_data.namespace)
        )
        ns = ns_result.scalar_one_or_none()
        if ns is None:
            ns = Namespace(name=input_data.namespace, description=f"Auto-created for {input_data.namespace}")
            session.add(ns)
            await session.flush()
        
        # Hash config for deduplication/debugging
        config_str = json.dumps(input_data.config.model_dump(), sort_keys=True)
        config_hash = hashlib.sha256(config_str.encode()).hexdigest()[:16]
        
        # Create job
        job = Job(
            namespace=input_data.namespace,
            job_type=JobType.CRAWL,
            status=JobStatus.QUEUED,
            config=input_data.config.model_dump(),
            pages_target=input_data.config.max_pages,
            minio_prefix=f"{input_data.namespace}/",
        )
        session.add(job)
        await session.commit()
        
        job_id = str(job.id)
        
        # Update prefix with job_id
        job.minio_prefix = f"{input_data.namespace}/{job_id}/"
        await session.commit()
        
        # Push to Redis queue
        await queue.enqueue_job(job_id)
        
        # Get queue position
        queue_pos = await queue.queue_depth()
        
        return StartCrawlJobOutput(
            success=True,
            job_id=job_id,
            status="queued",
            namespace=input_data.namespace,
            estimated="unknown",
            queue_position=queue_pos,
            config_hash=config_hash,
        )


async def job_status(input_data: JobStatusInput) -> JobStatusOutput:
    """Poll for job progress."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(Job).where(Job.id == uuid.UUID(input_data.job_id))
        )
        job = result.scalar_one_or_none()
        
        if job is None:
            return JobStatusOutput(
                success=False,
                job_id=input_data.job_id,
                status="not_found",
            )
        
        # Get Redis progress for real-time updates
        redis_progress = await queue.get_progress(input_data.job_id)
        
        # Calculate duration
        duration_seconds = 0
        if job.started_at:
            end_time = job.completed_at or datetime.utcnow()
            duration_seconds = int((end_time - job.started_at).total_seconds())
        
        # Estimate remaining
        eta_seconds = 0
        if job.pages_done > 0 and job.pages_target > 0:
            rate = job.pages_done / max(duration_seconds, 1)
            remaining = job.pages_target - job.pages_done
            eta_seconds = int(remaining / max(rate, 0.001))
        
        # Count files in MinIO
        files_count = 0
        try:
            if job.minio_prefix:
                objects = await storage.list_objects(prefix=job.minio_prefix)
                files_count = len(objects)
        except Exception:
            pass
        
        return JobStatusOutput(
            success=True,
            job_id=input_data.job_id,
            status=redis_progress.get("status") or (job.status.value if hasattr(job.status, 'value') else job.status),
            progress=JobProgress(
                pages_target=job.pages_target,
                pages_done=redis_progress.get("pages_done", job.pages_done),
                bytes_processed=redis_progress.get("bytes", job.bytes_processed),
                bytes_storage=redis_progress.get("bytes_storage", job.bytes_storage),
                errors_count=redis_progress.get("errors", job.errors_count),
                depth_current=0,  # TODO: track depth
                depth_max=job.config.get("max_depth", 0) if job.config else 0,
                queue_size_remaining=0,
            ),
            timing=JobTiming(
                created_at=job.created_at.isoformat() if job.created_at else None,
                started_at=job.started_at.isoformat() if job.started_at else None,
                completed_at=job.completed_at.isoformat() if job.completed_at else None,
                duration_seconds=duration_seconds,
                eta_seconds=eta_seconds,
            ),
            storage=JobStorage(
                bucket=job.minio_bucket,
                prefix=job.minio_prefix or "",
                files_count=files_count,
            ),
            results_ready=job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED),
            indexed=job.embedded,
        )


async def job_results(input_data: JobResultsInput) -> JobResultsOutput:
    """Get paginated result metadata."""
    async with async_session_factory() as session:
        job_id_uuid = uuid.UUID(input_data.job_id)
        
        # Verify job exists
        job_result = await session.execute(
            select(Job).where(Job.id == job_id_uuid)
        )
        job = job_result.scalar_one_or_none()
        if job is None:
            return JobResultsOutput(
                success=False,
                job_id=input_data.job_id,
                total_items=0,
            )
        
        # Build query
        query = select(JobItem).where(JobItem.job_id == job_id_uuid)
        
        # Apply filters
        filter_cfg = input_data.filter
        if filter_cfg.get("item_type"):
            query = query.where(JobItem.item_type == filter_cfg["item_type"])
        if filter_cfg.get("has_errors") is not None:
            # TODO: implement has_errors filter
            pass
        
        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total = await session.scalar(count_query) or 0
        
        # Paginate
        query = query.offset(input_data.offset).limit(input_data.limit)
        result = await session.execute(query)
        items = result.scalars().all()
        
        job_items = [
            JobResultItem(
                item_id=str(item.id),
                item_type=item.item_type.value,
                source_url=item.source_url or "",
                storage_path=item.source_file or "",
                word_count=item.word_count,
                created_at=item.created_at.isoformat() if item.created_at else "",
                has_extracted_data=item.extracted_data is not None,
            )
            for item in items
        ]
        
        return JobResultsOutput(
            success=True,
            job_id=input_data.job_id,
            total_items=total,
            offset=input_data.offset,
            limit=input_data.limit,
            items=job_items,
        )


async def cancel_job(input_data: CancelJobInput) -> CancelJobOutput:
    """Cancel a running or queued job."""
    async with async_session_factory() as session:
        job_id_uuid = uuid.UUID(input_data.job_id)
        result = await session.execute(
            select(Job).where(Job.id == job_id_uuid)
        )
        job = result.scalar_one_or_none()
        
        if job is None:
            return CancelJobOutput(success=False, status="not_found")
        
        if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
            return CancelJobOutput(
                success=True,
                status=job.status.value,
                pages_preserved=job.pages_done,
            )
        
        # Update status
        job.status = JobStatus.CANCELLED
        job.completed_at = datetime.utcnow()
        job.last_updated = datetime.utcnow()
        await session.commit()
        
        # Update Redis
        await queue.update_progress(
            input_data.job_id,
            pages_done=job.pages_done,
            status="cancelled",
        )
        
        return CancelJobOutput(
            success=True,
            status="cancelled",
            pages_preserved=job.pages_done,
        )


async def delete_job(input_data: DeleteJobInput) -> DeleteJobOutput:
    """Delete a job and optionally its storage."""
    async with async_session_factory() as session:
        job_id_uuid = uuid.UUID(input_data.job_id)
        result = await session.execute(
            select(Job).where(Job.id == job_id_uuid)
        )
        job = result.scalar_one_or_none()
        
        if job is None:
            return DeleteJobOutput(success=False, storage_deleted_bytes=0)
        
        deleted_bytes = 0
        
        if input_data.delete_storage and job.minio_prefix:
            try:
                objects = await storage.list_objects(prefix=job.minio_prefix)
                for obj in objects:
                    deleted_bytes += obj.get("size", 0)
                await storage.remove_prefix(job.minio_prefix)
            except Exception:
                pass
        
        # Delete from database (cascade will handle job_items, entities)
        await session.execute(delete(Job).where(Job.id == job_id_uuid))
        await session.commit()
        
        return DeleteJobOutput(
            success=True,
            storage_deleted_bytes=deleted_bytes,
        )
