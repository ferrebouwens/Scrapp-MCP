-- init.sql
-- Lucidient Research MCP v1.0 - PostgreSQL Schema

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";  -- For text search fallback

-- Namespaces isolate agents/projects
CREATE TABLE namespaces (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) UNIQUE NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    retention_days INTEGER DEFAULT 0  -- 0 = infinite
);

-- Jobs table: single source of truth for all async operations
CREATE TABLE jobs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    namespace VARCHAR(255) NOT NULL DEFAULT 'default',
    job_type VARCHAR(50) NOT NULL CHECK (job_type IN (
        'fetch', 'crawl', 'browser_session', 'extract', 
        'embed', 'convert', 'batch_process'
    )),
    status VARCHAR(50) NOT NULL DEFAULT 'pending' CHECK (status IN (
        'pending', 'queued', 'running', 'paused', 
        'completed', 'failed', 'cancelled'
    )),

    -- Configuration (immutable after creation)
    config JSONB NOT NULL DEFAULT '{}',

    -- Progress tracking
    pages_target INTEGER DEFAULT 0,      -- 0 = unlimited
    pages_done INTEGER DEFAULT 0,
    bytes_processed BIGINT DEFAULT 0,
    bytes_storage BIGINT DEFAULT 0,
    errors_count INTEGER DEFAULT 0,

    -- Timing
    created_at TIMESTAMP DEFAULT NOW(),
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    last_updated TIMESTAMP DEFAULT NOW(),

    -- Results
    result_summary JSONB DEFAULT '{}',
    error_log JSONB DEFAULT '[]',

    -- Storage pointers
    minio_bucket VARCHAR(255) DEFAULT 'research',
    minio_prefix VARCHAR(500),  -- e.g., "agent_hermes/job_abc/"

    -- Indexing status
    embedded BOOLEAN DEFAULT FALSE,
    chunks_count INTEGER DEFAULT 0,

    FOREIGN KEY (namespace) REFERENCES namespaces(name) ON DELETE CASCADE
);

-- Individual page/file records within a job
CREATE TABLE job_items (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    job_id UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    item_type VARCHAR(50) NOT NULL CHECK (item_type IN (
        'html', 'markdown', 'screenshot', 'pdf', 
        'structured_json', 'chunk', 'raw_file'
    )),
    source_url TEXT,
    source_file VARCHAR(500),  -- path in MinIO
    extracted_data JSONB,
    word_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_job_items_job_id ON job_items(job_id);

-- For quick lookups without RAG
CREATE TABLE extracted_entities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    job_id UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    entity_type VARCHAR(100) NOT NULL,  -- 'lead', 'company', 'email', 'price', etc.
    entity_value TEXT NOT NULL,
    context TEXT,  -- surrounding text
    source_url TEXT,
    confidence FLOAT DEFAULT 1.0,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW()
);

-- Indexes for performance
CREATE INDEX idx_jobs_namespace ON jobs(namespace);
CREATE INDEX idx_jobs_status ON jobs(status);
CREATE INDEX idx_jobs_created ON jobs(created_at);
CREATE INDEX idx_entities_type ON extracted_entities(entity_type);
CREATE INDEX idx_entities_job ON extracted_entities(job_id);
