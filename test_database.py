"""
Test that database.py imports correctly and models are well-formed.

Run with: pytest test_database.py -v
"""

import pytest
import sys
import os

# Ensure mcp/models is on path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "mcp"))

from models.database import (
    Base,
    Namespace,
    Job,
    JobItem,
    ExtractedEntity,
    JobType,
    JobStatus,
    ItemType,
    engine,
    async_session_factory,
    get_db_session,
    init_db,
    close_db,
)


def test_imports():
    """Verify all symbols import without error."""
    assert Base is not None
    assert Namespace is not None
    assert Job is not None
    assert JobItem is not None
    assert ExtractedEntity is not None
    assert JobType is not None
    assert JobStatus is not None
    assert ItemType is not None
    assert engine is not None
    assert async_session_factory is not None


def test_namespace_model():
    """Verify Namespace model structure."""
    assert Namespace.__tablename__ == "namespaces"
    cols = {c.name for c in Namespace.__table__.columns}
    assert "id" in cols
    assert "name" in cols
    assert "description" in cols
    assert "created_at" in cols
    assert "retention_days" in cols


def test_job_model():
    """Verify Job model structure matches spec."""
    assert Job.__tablename__ == "jobs"
    cols = {c.name for c in Job.__table__.columns}
    expected = {
        "id",
        "namespace",
        "job_type",
        "status",
        "config",
        "pages_target",
        "pages_done",
        "bytes_processed",
        "bytes_storage",
        "errors_count",
        "created_at",
        "started_at",
        "completed_at",
        "last_updated",
        "result_summary",
        "error_log",
        "minio_bucket",
        "minio_prefix",
        "embedded",
        "chunks_count",
    }
    assert expected.issubset(cols)

    # Verify CHECK constraints exist
    constraints = {c.name for c in Job.__table__.constraints}
    assert "ck_jobs_job_type" in constraints
    assert "ck_jobs_status" in constraints


def test_job_item_model():
    """Verify JobItem model structure."""
    assert JobItem.__tablename__ == "job_items"
    cols = {c.name for c in JobItem.__table__.columns}
    assert "id" in cols
    assert "job_id" in cols
    assert "item_type" in cols
    assert "source_url" in cols
    assert "source_file" in cols
    assert "extracted_data" in cols
    assert "word_count" in cols
    assert "created_at" in cols


def test_extracted_entity_model():
    """Verify ExtractedEntity model structure."""
    assert ExtractedEntity.__tablename__ == "extracted_entities"
    cols = {c.name for c in ExtractedEntity.__table__.columns}
    assert "id" in cols
    assert "job_id" in cols
    assert "entity_type" in cols
    assert "entity_value" in cols
    assert "context" in cols
    assert "source_url" in cols
    assert "confidence" in cols
    assert "metadata" in cols
    assert "created_at" in cols


def test_enum_values():
    """Verify enum values match spec."""
    assert JobType.FETCH.value == "fetch"
    assert JobType.CRAWL.value == "crawl"
    assert JobType.BROWSER_SESSION.value == "browser_session"
    assert JobType.EXTRACT.value == "extract"
    assert JobType.EMBED.value == "embed"
    assert JobType.CONVERT.value == "convert"
    assert JobType.BATCH_PROCESS.value == "batch_process"

    assert JobStatus.PENDING.value == "pending"
    assert JobStatus.QUEUED.value == "queued"
    assert JobStatus.RUNNING.value == "running"
    assert JobStatus.PAUSED.value == "paused"
    assert JobStatus.COMPLETED.value == "completed"
    assert JobStatus.FAILED.value == "failed"
    assert JobStatus.CANCELLED.value == "cancelled"

    assert ItemType.HTML.value == "html"
    assert ItemType.MARKDOWN.value == "markdown"
    assert ItemType.SCREENSHOT.value == "screenshot"
    assert ItemType.PDF.value == "pdf"
    assert ItemType.STRUCTURED_JSON.value == "structured_json"
    assert ItemType.CHUNK.value == "chunk"
    assert ItemType.RAW_FILE.value == "raw_file"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
