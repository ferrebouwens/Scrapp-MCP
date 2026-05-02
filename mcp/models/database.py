"""
Lucidient Research MCP v1.0 - SQLAlchemy Async Database Layer

Provides async engine, session factory, and declarative models
matching the PostgreSQL schema from init.sql exactly.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import Any, AsyncGenerator, List, Optional

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    select,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

POSTGRES_URL: str = os.environ.get(
    "POSTGRES_URL",
    "postgresql://postgres:postgres@postgres:5432/mcp",
)

# Convert sync URL to async URL (postgresql:// -> postgresql+asyncpg://)
ASYNC_DATABASE_URL: str = POSTGRES_URL.replace(
    "postgresql://", "postgresql+asyncpg://"
)

# ---------------------------------------------------------------------------
# Base & Enums
# ---------------------------------------------------------------------------

class Base(DeclarativeBase):
    """Base class for all ORM models."""


class JobType(str, PyEnum):
    """Allowed job types matching CHECK constraint in init.sql."""

    FETCH = "fetch"
    CRAWL = "crawl"
    BROWSER_SESSION = "browser_session"
    EXTRACT = "extract"
    EMBED = "embed"
    CONVERT = "convert"
    BATCH_PROCESS = "batch_process"


class JobStatus(str, PyEnum):
    """Allowed job statuses matching CHECK constraint in init.sql."""

    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ItemType(str, PyEnum):
    """Allowed job item types matching CHECK constraint in init.sql."""

    HTML = "html"
    MARKDOWN = "markdown"
    SCREENSHOT = "screenshot"
    PDF = "pdf"
    STRUCTURED_JSON = "structured_json"
    CHUNK = "chunk"
    RAW_FILE = "raw_file"


# ---------------------------------------------------------------------------
# Engine & Session
# ---------------------------------------------------------------------------

engine = create_async_engine(
    ASYNC_DATABASE_URL,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
    echo=False,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session for dependency injection."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class Namespace(Base):
    """Logical partition isolating one agent/project's data."""

    __tablename__ = "namespaces"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=datetime.utcnow,
    )
    retention_days: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )  # 0 = infinite

    jobs: Mapped[List["Job"]] = relationship(
        "Job",
        back_populates="namespace_obj",
        cascade="all, delete-orphan",
    )


class Job(Base):
    """Single source of truth for all async operations."""

    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    namespace: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("namespaces.name", ondelete="CASCADE"),
        nullable=False,
        default="default",
    )
    job_type: Mapped[JobType] = mapped_column(
        String(50),
        nullable=False,
    )
    status: Mapped[JobStatus] = mapped_column(
        String(50),
        nullable=False,
        default=JobStatus.PENDING,
    )

    # Configuration (immutable after creation)
    config: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    # Progress tracking
    pages_target: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )  # 0 = unlimited
    pages_done: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    bytes_processed: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
    )
    bytes_storage: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
    )
    errors_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    # Timing
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=datetime.utcnow,
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=False),
        nullable=True,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=False),
        nullable=True,
    )
    last_updated: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    # Results
    result_summary: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    error_log: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    # Storage pointers
    minio_bucket: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="research",
    )
    minio_prefix: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )  # e.g., "agent_hermes/job_abc/"

    # Indexing status
    embedded: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    chunks_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    namespace_obj: Mapped["Namespace"] = relationship(
        "Namespace",
        back_populates="jobs",
    )
    job_items: Mapped[List["JobItem"]] = relationship(
        "JobItem",
        back_populates="job",
        cascade="all, delete-orphan",
    )
    extracted_entities: Mapped[List["ExtractedEntity"]] = relationship(
        "ExtractedEntity",
        back_populates="job",
        cascade="all, delete-orphan",
    )

    # Table-level CHECK constraints matching init.sql
    __table_args__ = (
        CheckConstraint(
            "job_type IN ('fetch', 'crawl', 'browser_session', 'extract', 'embed', 'convert', 'batch_process')",
            name="ck_jobs_job_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'queued', 'running', 'paused', 'completed', 'failed', 'cancelled')",
            name="ck_jobs_status",
        ),
    )


class JobItem(Base):
    """Individual page/file records within a job."""

    __tablename__ = "job_items"
    __table_args__ = (
        CheckConstraint(
            "item_type IN ('html', 'markdown', 'screenshot', 'pdf', 'structured_json', 'chunk', 'raw_file')",
            name="ck_job_items_item_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_type: Mapped[ItemType] = mapped_column(
        String(50),
        nullable=False,
    )
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_file: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )  # path in MinIO
    extracted_data: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
    )
    word_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=datetime.utcnow,
    )

    job: Mapped["Job"] = relationship("Job", back_populates="job_items")


class ExtractedEntity(Base):
    """Structured entities extracted from job data for quick lookups without RAG."""

    __tablename__ = "extracted_entities"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    entity_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )  # 'lead', 'company', 'email', 'price', etc.
    entity_value: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confidence: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=1.0,
    )
    entity_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSON,
        nullable=False,
        default=dict,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=datetime.utcnow,
    )

    job: Mapped["Job"] = relationship(
        "Job",
        back_populates="extracted_entities",
    )


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

async def init_db() -> None:
    """Create all tables if they do not exist (idempotent)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """Dispose the async engine and close all connections."""
    await engine.dispose()
