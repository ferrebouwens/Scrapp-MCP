# LUCIDIENT RESEARCH MCP v1.0
## The Limitless Research Operating System
### Build Specification for AI Agent Team

---

## 1. DESIGN MANIFESTO

### 1.1 Core Philosophy: Zero Limits Contract

This MCP server is not a "web scraper." It is a **Research Operating System** — a universal backend where any agent, tool, or workflow can perform research at any scale without architectural changes.

**The Five Rules of Zero Limits:**

1. **No Artificial Caps:** If an agent requests `max_pages=0` (unlimited) and `depth=10`, the system queues it. The only limit is physical storage.
2. **No Data Through MCP:** MCP tool responses contain only `job_id`, `status`, and `pointers`. Raw data never transits through the MCP protocol.
3. **Async Everything:** Every operation that touches the network or processes files is a background job. The agent polls or listens. No timeouts.
4. **Namespace Isolation:** Every agent/project writes to its own storage prefix. Same tools, zero collisions.
5. **Composable Primitives:** The system provides atomic operations (fetch, store, chunk, embed, query). The agent composes them into research strategies.

### 1.2 Problem This Solves

You currently maintain:
- A quick-lookup tool for your normal agent
- A heavy crawler for your research agent
- A lead extractor for your sales tool
- Future tools you have not built yet

**This MCP replaces all of them.** You configure agent behavior outside the MCP. The MCP itself is agent-agnostic.

---

## 2. SYSTEM ARCHITECTURE

### 2.1 High-Level Diagram

```
+-----------------------------------------------------------------------------+
|                              AGENT LAYER                                     |
|  +--------------+  +--------------+  +--------------+  +--------------+   |
|  | Normal Agent |  | Deep Research|  | Sales Tool   |  | Future Agent |   |
|  |   (Hermes)   |  |    Agent     |  |   (Leads)    |  |     ???      |   |
|  +------+-------+  +------+-------+  +------+-------+  +------+-------+   |
+--------+----------------+----------------+----------------+-----------------+
          |                |                |                |
          +----------------+----------------+----------------+
                                    |
                          +---------+----------+
                          |   MCP ROUTER         |  FastMCP (HTTP/SSE)
                          |   Port: 3001         |
                          |   /sse  /messages    |
                          +---------+----------+
                                    |
              +---------------------+---------------------+
              |                     |                     |
       +------+------+      +------+------+      +------+------+
       |   Redis     |      |   SQLite    |      |   Ollama    |
       |   Queue     |      |   Metadata  |      |   Embed API |
       |   :6379     |      |   (Jobs DB) |      |   :11434    |
       +------+------+      +-------------+      +-------------+
              |
       +------+------+
       | WORKER POOL |  Docker Scalable
       |  crawl4ai   |  1 -> 20+ containers
       |  Playwright |
       +------+------+
              |
    +---------+----------+--------------+
    |                    |              |
+---v----+        +------v------+ +---v-----+
| MinIO  |        |   Chroma    | | Local   |
| (S3)   |        |  Vector DB  | |  Cache  |
| :9000  |        |   :8000     | | (TTL)   |
+--------+        +-------------+ +---------+
```

### 2.2 Component Responsibilities

| Component | Role | Why It Was Chosen |
|-----------|------|-------------------|
| **FastMCP** | MCP Protocol Layer | Python-native, async-first, SSE transport support |
| **Redis** | Job Queue + Pub/Sub | Lightweight, no broker complexity, lists + streams |
| **PostgreSQL** | Job Metadata + Namespaces | ACID for concurrent worker writes, JSONB for flexible schemas |
| **MinIO** | Object Storage | S3-compatible, self-hosted, unlimited scale-up |
| **Chroma** | Vector Database | Embedded mode possible, zero-config startup, fast filtering |
| **Ollama** | Local Embedding Inference | Runs `google/embedgemma4` 300M locally, zero API tokens, zero limits |
| **crawl4ai** | Crawling Engine | Async, Playwright integration, markdown extraction |
| **Playwright** | Browser Automation | Chromium/Firefox/WebKit for JS-heavy sites |

### 2.3 Data Flow Principles

1. **Agent sends request** -> MCP validates -> writes to Postgres + Redis -> returns `job_id` immediately.
2. **Worker polls Redis** -> claims job -> crawls/processes -> streams writes to MinIO -> updates Postgres progress.
3. **Agent queries status** via `job_status(job_id)` -> gets progress, storage used, estimated completion.
4. **Agent queries content** via `query_index()` or `get_chunk()` -> MCP reads from Chroma/MinIO -> returns small, relevant slices.
5. **Agent never holds bulk data.** It holds `job_id` and asks questions.

---

## 3. TECHNOLOGY STACK (Pinned Versions)

```
Python              3.11+
fastmcp             2.0+
crawl4ai            0.5+
playwright          1.50+
redis               5.0+
psycopg2-binary     2.9+
minio               7.2+
chromadb            0.6+
ollama-python       0.4+
sentence-transformers 3.0+   (fallback if Ollama unavailable)
pydantic            2.0+
uvicorn             0.30+
```

### 3.1 Embedding Model: Google EmbedGemma4 300M

**Primary Integration:** Ollama
```bash
# Pull model on Ollama service startup
ollama pull embed-gemma:300m
# or if exact name differs:
ollama pull google/embedgemma4:300m
```

**Fallback Integration:** HuggingFace `sentence-transformers`
```python
from sentence_transformers import SentenceTransformer
model = SentenceTransformer("google/embedgemma4-300m")
```

**Embedding Configuration:**
- **Dimension:** 768 (verify on pull; update config if different)
- **Max Sequence Length:** 512 tokens
- **Chunk Size:** 512 tokens with 50-token overlap
- **Batch Size:** 32 (configurable per worker)
- **Device:** CPU default; GPU auto-detected if CUDA available

---

## 4. INFRASTRUCTURE SPECIFICATION

### 4.1 Docker Compose Topology

```yaml
# docker-compose.yml
version: "3.8"

services:
  mcp-router:
    build: ./mcp
    ports:
      - "3001:3001"
    environment:
      - REDIS_URL=redis://redis:6379
      - POSTGRES_URL=postgresql://postgres:postgres@postgres:5432/mcp
      - MINIO_ENDPOINT=minio:9000
      - MINIO_ACCESS_KEY=minioadmin
      - MINIO_SECRET_KEY=minioadmin
      - CHROMA_HOST=chroma
      - CHROMA_PORT=8000
      - OLLAMA_HOST=http://ollama:11434
      - DEFAULT_EMBED_MODEL=embed-gemma:300m
    depends_on:
      - redis
      - postgres
      - minio
      - chroma
    volumes:
      - ./mcp:/app
    command: uvicorn server:app --host 0.0.0.0 --port 3001

  worker:
    build: ./worker
    environment:
      - REDIS_URL=redis://redis:6379
      - POSTGRES_URL=postgresql://postgres:postgres@postgres:5432/mcp
      - MINIO_ENDPOINT=minio:9000
      - MINIO_ACCESS_KEY=minioadmin
      - MINIO_SECRET_KEY=minioadmin
      - CHROMA_HOST=chroma
      - CHROMA_PORT=8000
      - OLLAMA_HOST=http://ollama:11434
      - DEFAULT_EMBED_MODEL=embed-gemma:300m
      - MAX_WORKER_MEMORY_MB=2048
    depends_on:
      - redis
      - postgres
      - minio
      - chroma
      - ollama
    volumes:
      - ./worker:/app
    deploy:
      replicas: 2
      resources:
        limits:
          memory: 2G
    command: python worker.py

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: mcp
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./init.sql:/docker-entrypoint-initdb.d/init.sql

  minio:
    image: minio/minio:latest
    ports:
      - "9000:9000"
      - "9001:9001"
    environment:
      MINIO_ROOT_USER: minioadmin
      MINIO_ROOT_PASSWORD: minioadmin
    volumes:
      - minio_data:/data
    command: server /data --console-address ":9001"

  chroma:
    image: chromadb/chroma:latest
    ports:
      - "8000:8000"
    volumes:
      - chroma_data:/chroma/chroma
    environment:
      - IS_PERSISTENT=TRUE
      - PERSIST_DIRECTORY=/chroma/chroma

  ollama:
    image: ollama/ollama:latest
    ports:
      - "11434:11434"
    volumes:
      - ollama_data:/root/.ollama
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]
    # GPU optional. CPU works fine for 300M model.

volumes:
  redis_data:
  postgres_data:
  minio_data:
  chroma_data:
  ollama_data:
```

### 4.2 Network Topology

All services communicate over Docker internal network. Only these ports are exposed to host:
- `3001` — MCP Server (agent entry point)
- `9001` — MinIO Console (admin only)
- `11434` — Ollama (optional external access)

---

## 5. DATA MODELS & DATABASE SCHEMAS

### 5.1 PostgreSQL Schema

```sql
-- init.sql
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

CREATE INDEX idx_jobs_namespace ON jobs(namespace);
CREATE INDEX idx_jobs_status ON jobs(status);
CREATE INDEX idx_jobs_created ON jobs(created_at);
CREATE INDEX idx_entities_type ON extracted_entities(entity_type);
CREATE INDEX idx_entities_job ON extracted_entities(job_id);
```

### 5.2 Redis Key Schema

```
# Job Queues (Redis Lists)
mcp:queue:pending       -> LPUSH / BRPOP by workers
mcp:queue:running       -> Hash of job_id -> worker_id
mcp:queue:failed        -> LPUSH for dead letter

# Job Progress (Redis Hashes, TTL 7 days)
mcp:job:{job_id}:progress  -> {pages_done, bytes, errors, status}
mcp:job:{job_id}:results   -> JSON array of completed page pointers

# Pub/Sub Channels
mcp:events:{namespace}     -> Broadcast job updates to listening agents
mcp:events:{job_id}        -> Direct job-specific events

# Rate Limiting (if needed per domain)
mcp:ratelimit:{domain_hash} -> Sliding window counter
```

### 5.3 MinIO Bucket Structure

```
Bucket: research (single bucket, namespace prefixes)

Prefix Structure:
{namespace}/{job_id}/
  |-- raw/
  |   |-- pages/
  |   |   |-- {uuid}.html
  |   |   |-- {uuid}.png          (screenshots)
  |   |   |-- {uuid}.pdf
  |   |-- uploads/                (user-uploaded files)
  |       |-- document.pdf
  |       |-- spreadsheet.xlsx
  |-- processed/
  |   |-- pages/
  |   |   |-- {uuid}.md           (markdown)
  |   |   |-- {uuid}.json        (structured extraction)
  |   |   |-- {uuid}_links.json  (discovered links)
  |   |-- merged/
  |       |-- all_markdown.md     (concatenated for download)
  |-- chunks/
  |   |-- {uuid}_chunk_{n}.json   {text, source_url, index, tokens}
  |   |-- manifest.json          (maps chunks to sources)
  |-- index/
      |-- chroma_snapshot/        (optional Chroma backup)
```

### 5.4 Chroma Collection Naming

```
Collection per namespace: "research_{namespace}"

Document metadata per vector:
{
  "job_id": "uuid",
  "item_id": "uuid",
  "source_url": "https://...",
  "chunk_index": 42,
  "word_count": 150,
  "job_type": "crawl"
}
```

---

## 6. MCP TOOL API REFERENCE

### Tool Design Rules
1. Every tool is **atomic** — it does one thing.
2. Every tool that produces data returns a **pointer**, not the data itself.
3. Every tool accepts a `namespace` parameter. If omitted, uses `default`.
4. No tool enforces artificial limits. Validation checks types, not magnitudes.

---

### CATEGORY A: DIRECT FETCH (Synchronous, Small Data)

#### `fetch_page`
**Purpose:** Quick single-page fetch. Returns directly for small payloads; stores if instructed.

**Input Schema:**
```json
{
  "url": "string (required)",
  "namespace": "string (default: 'default')",
  "output_formats": ["markdown", "html", "links", "screenshot"],
  "browser_config": {
    "headless": true,
    "browser_type": "chromium|firefox|webkit",
    "viewport_width": 1280,
    "viewport_height": 720,
    "user_agent": "string|null",
    "extra_headers": {},
    "proxy": "string|null"
  },
  "crawl_config": {
    "wait_for_selector": "string|null",
    "wait_for_timeout": 5000,
    "js_code": "string|null",
    "word_count_threshold": 5,
    "light_mode": false,
    "text_mode": false,
    "cache_mode": "enabled|disabled|bypass"
  },
  "extraction": {
    "schema": "object|null",
    "strategy": "llm|css|regex|none"
  },
  "storage": {
    "store_raw": false,
    "store_processed": true,
    "ttl_seconds": 300
  }
}
```

**Output Schema:**
```json
{
  "success": true,
  "job_id": "uuid|null",
  "data": {
    "url": "string",
    "title": "string",
    "markdown": "string (truncated if >50KB; full in storage)",
    "html_length": 0,
    "links": ["string"],
    "screenshot_base64": "string|null"
  },
  "storage": {
    "bucket": "string",
    "prefix": "string|null"
  },
  "metadata": {
    "fetch_time_ms": 0,
    "word_count": 0,
    "timestamp": "ISO8601"
  }
}
```

**Behavior:**
- If `store_processed=true`, writes to MinIO under `{namespace}/quick_fetches/{uuid}/`.
- If markdown > 50KB, returns first 50KB + pointer to full file.
- TTL: auto-delete from MinIO after `ttl_seconds` if set.

---

### CATEGORY B: ASYNC JOBS (Background Processing)

#### `start_crawl_job`
**Purpose:** Queue a large-scale crawl. Returns immediately.

**Input Schema:**
```json
{
  "namespace": "string (default: 'default')",
  "seeds": ["string (required, 1+ URLs)"],
  "config": {
    "max_depth": 2,
    "max_pages": 0,
    "include_patterns": ["regex"],
    "exclude_patterns": ["regex"],
    "same_domain_only": true,
    "subdomains_allowed": false,
    "link_discovery": {
      "mode": "css|xpath|regex|sitemap",
      "selector": "a[href]",
      "attribute": "href"
    },
    "browser_config": {
      "headless": true,
      "browser_type": "chromium",
      "viewport_width": 1280,
      "viewport_height": 720,
      "user_agent": null,
      "extra_headers": {},
      "proxy": null
    },
    "crawl_config": {
      "word_count_threshold": 5,
      "light_mode": false,
      "text_mode": false,
      "cache_mode": "enabled",
      "wait_for_timeout": 5000,
      "js_code_before": null,
      "js_code_after": null
    },
    "output_formats": ["markdown", "html", "screenshot", "links"],
    "extraction": {
      "schema": null,
      "strategy": "none"
    },
    "rate_limit_ms": 1000,
    "respect_robots_txt": true,
    "custom_robots_user_agent": "LucidientBot/1.0"
  },
  "processing": {
    "auto_chunk": true,
    "auto_embed": false,
    "chunk_size": 512,
    "chunk_overlap": 50
  }
}
```

**Output Schema:**
```json
{
  "success": true,
  "job_id": "uuid",
  "status": "queued",
  "namespace": "string",
  "estimated": "unknown",
  "queue_position": 0,
  "config_hash": "sha256"
}
```

**Behavior:**
- `max_pages=0` means unlimited. Worker stops only when queue is empty or depth reached.
- Writes to Postgres immediately with status `queued`.
- Pushes to Redis list `mcp:queue:pending`.
- If `auto_embed=true`, worker calls embedding step after crawl completes.

---

#### `job_status`
**Purpose:** Poll for progress.

**Input Schema:**
```json
{
  "job_id": "uuid (required)"
}
```

**Output Schema:**
```json
{
  "success": true,
  "job_id": "uuid",
  "status": "pending|queued|running|paused|completed|failed|cancelled",
  "progress": {
    "pages_target": 0,
    "pages_done": 0,
    "bytes_processed": 0,
    "bytes_storage": 0,
    "errors_count": 0,
    "depth_current": 0,
    "depth_max": 0,
    "queue_size_remaining": 0
  },
  "timing": {
    "created_at": "ISO8601",
    "started_at": "ISO8601|null",
    "completed_at": "ISO8601|null",
    "duration_seconds": 0,
    "eta_seconds": 0
  },
  "storage": {
    "bucket": "string",
    "prefix": "string",
    "files_count": 0
  },
  "results_ready": false,
  "indexed": false
}
```

---

#### `job_results`
**Purpose:** Get paginated result metadata (not full data).

**Input Schema:**
```json
{
  "job_id": "uuid (required)",
  "offset": 0,
  "limit": 50,
  "filter": {
    "item_type": "html|markdown|screenshot|structured_json",
    "has_errors": false
  }
}
```

**Output Schema:**
```json
{
  "success": true,
  "job_id": "uuid",
  "total_items": 0,
  "offset": 0,
  "limit": 50,
  "items": [
    {
      "item_id": "uuid",
      "item_type": "markdown",
      "source_url": "https://...",
      "storage_path": "s3://...",
      "word_count": 0,
      "created_at": "ISO8601",
      "has_extracted_data": false
    }
  ]
}
```

---

#### `cancel_job`
**Input:** `{"job_id": "uuid"}`
**Output:** `{"success": true, "status": "cancelled", "pages_preserved": 0}`

#### `delete_job`
**Input:** `{"job_id": "uuid", "delete_storage": true}`
**Output:** `{"success": true, "storage_deleted_bytes": 0}`

---

### CATEGORY C: BROWSER AUTOMATION (Stateful Sessions)

#### `browser_session_create`
**Purpose:** Create a persistent Playwright context for multi-step automation.

**Input Schema:**
```json
{
  "namespace": "string (default: 'default')",
  "config": {
    "browser_type": "chromium|firefox|webkit",
    "headless": true,
    "viewport": {"width": 1280, "height": 720},
    "user_agent": null,
    "locale": "en-US",
    "timezone": "UTC",
    "geolocation": null,
    "permissions": [],
    "extra_headers": {},
    "proxy": null,
    "storage_state": null
  },
  "storage": {
    "persist_cookies": true,
    "persist_localstorage": true,
    "session_ttl_minutes": 30
  }
}
```

**Output:**
```json
{
  "success": true,
  "session_id": "uuid",
  "namespace": "string",
  "ws_endpoint": "ws://...",
  "expires_at": "ISO8601"
}
```

**Behavior:**
- Session state stored in Redis with TTL.
- Workers can claim session and execute commands.
- Session files (cookies, localStorage) backed to MinIO on expiration.

---

#### `browser_navigate`
**Input:**
```json
{
  "session_id": "uuid",
  "url": "string",
  "wait_until": "load|domcontentloaded|networkidle|commit",
  "timeout": 30000,
  "referer": null
}
```

**Output:**
```json
{
  "success": true,
  "url": "string",
  "title": "string",
  "load_time_ms": 0,
  "content_length": 0
}
```

#### `browser_interact`
**Input:**
```json
{
  "session_id": "uuid",
  "actions": [
    {
      "type": "click|type|select|scroll|wait|upload|keypress",
      "selector": "string",
      "value": "string|null",
      "delay_ms": 0,
      "wait_after_ms": 1000
    }
  ],
  "timeout": 30000
}
```

**Output:**
```json
{
  "success": true,
  "actions_completed": 0,
  "final_url": "string",
  "snapshot": {
    "html_length": 0,
    "text_preview": "string (first 1000 chars)",
    "storage_path": "s3://..."
  }
}
```

#### `browser_extract`
**Input:**
```json
{
  "session_id": "uuid",
  "mode": "css|xpath|text|attribute|json_schema|llm",
  "selector": "string|null",
  "attribute": "string|null",
  "schema": "object|null",
  "multiple": true
}
```

**Output:**
```json
{
  "success": true,
  "results": [],
  "count": 0
}
```

#### `browser_screenshot`
**Input:**
```json
{
  "session_id": "uuid",
  "selector": null,
  "full_page": false,
  "clip": null,
  "type": "png|jpeg",
  "quality": 80
}
```

**Output:**
```json
{
  "success": true,
  "base64": "string",
  "storage_path": "s3://...",
  "dimensions": {"width": 0, "height": 0}
}
```

#### `browser_close`
**Input:** `{"session_id": "uuid", "save_state": true}`
**Output:** `{"success": true, "state_saved_to": "s3://..."}`

---

### CATEGORY D: EXTRACTION & PROCESSING

#### `extract_structured`
**Purpose:** Run extraction on stored job data without re-fetching.

**Input Schema:**
```json
{
  "job_id": "uuid (required)",
  "target": {
    "scope": "all|last_n|specific_items",
    "item_ids": ["uuid"],
    "last_n": 0
  },
  "extraction": {
    "strategy": "css|xpath|regex|json_schema|llm",
    "schema": {
      "type": "object",
      "properties": {}
    },
    "css_selector": null,
    "regex_pattern": null,
    "llm_prompt": null,
    "llm_model": null
  },
  "output": {
    "format": "json|csv",
    "store_results": true,
    "deduplicate": true
  }
}
```

**Output Schema:**
```json
{
  "success": true,
  "job_id": "uuid",
  "extraction_job_id": "uuid",
  "records_found": 0,
  "records_unique": 0,
  "storage_path": "s3://...",
  "preview": [{}, {}]
}
```

---

#### `extract_entities`
**Purpose:** Extract specific entity types (leads, emails, prices, etc.) across a job.

**Input:**
```json
{
  "job_id": "uuid",
  "entity_types": ["email", "phone", "company", "person", "price", "url"],
  "confidence_threshold": 0.7,
  "store_in_db": true
}
```

**Output:**
```json
{
  "success": true,
  "entities": {
    "email": [{"value": "...", "context": "...", "source_url": "...", "confidence": 1.0}],
    "company": []
  },
  "total_found": 0,
  "storage_path": "s3://..."
}
```

---

#### `convert_document`
**Purpose:** Ingest uploaded files (PDF, DOCX, etc.) into the system.

**Input:**
```json
{
  "namespace": "string",
  "source": {
    "type": "url|base64|minio_path",
    "value": "string"
  },
  "filename": "string",
  "output_formats": ["markdown", "text", "structured"],
  "auto_chunk": true,
  "auto_embed": false
}
```

**Output:**
```json
{
  "success": true,
  "job_id": "uuid",
  "pages_converted": 0,
  "storage_path": "s3://...",
  "markdown_preview": "string"
}
```

---

### CATEGORY E: RAG & VECTOR QUERY

#### `embed_job`
**Purpose:** Chunk and vectorize an existing job's content.

**Input Schema:**
```json
{
  "job_id": "uuid (required)",
  "config": {
    "chunk_size": 512,
    "chunk_overlap": 50,
    "model": "embed-gemma:300m",
    "embedding_provider": "ollama|sentence_transformers",
    "batch_size": 32,
    "skip_existing": true
  },
  "target": {
    "scope": "all|markdown_only|structured_only",
    "item_ids": []
  }
}
```

**Output Schema:**
```json
{
  "success": true,
  "job_id": "uuid",
  "chunks_created": 0,
  "chunks_embedded": 0,
  "vectors_dimension": 768,
  "collection_name": "research_default",
  "duration_seconds": 0,
  "storage_used_bytes": 0
}
```

**Behavior:**
- Reads markdown from MinIO.
- Chunks using token-aware splitting (tiktoken or equivalent).
- Calls Ollama embedding endpoint in batches.
- Writes to Chroma collection `research_{namespace}`.
- Updates `jobs.embedded=true` and `jobs.chunks_count`.

---

#### `query_index`
**Purpose:** Semantic search across embedded jobs.

**Input Schema:**
```json
{
  "namespace": "string (default: 'default')",
  "job_ids": ["uuid"],
  "query": "string (required)",
  "filters": {
    "source_url_pattern": null,
    "date_from": null,
    "date_to": null,
    "job_types": ["crawl", "fetch"]
  },
  "retrieval": {
    "top_k": 10,
    "min_score": 0.0,
    "include_metadata": true,
    "rerank": false
  },
  "output": {
    "include_text": true,
    "max_text_length": 2000,
    "include_source_url": true
  }
}
```

**Output Schema:**
```json
{
  "success": true,
  "query": "string",
  "results": [
    {
      "chunk_id": "uuid",
      "job_id": "uuid",
      "source_url": "https://...",
      "text": "string (truncated to max_text_length)",
      "score": 0.95,
      "metadata": {
        "chunk_index": 42,
        "word_count": 150,
        "job_type": "crawl"
      }
    }
  ],
  "total_found": 0,
  "query_time_ms": 0
}
```

---

#### `get_chunk`
**Purpose:** Retrieve a specific chunk by ID (for follow-up questions).

**Input:** `{"chunk_id": "uuid", "include_adjacent": 2}`
**Output:** Full chunk text + adjacent chunks for context window expansion.

---

#### `rag_query`
**Purpose:** Higher-level RAG that aggregates chunks into a context window for LLM consumption.

**Input Schema:**
```json
{
  "namespace": "string",
  "job_ids": ["uuid"],
  "query": "string",
  "retrieval": {
    "top_k": 20,
    "max_context_tokens": 8000,
    "context_strategy": "concatenate|hierarchical|map_reduce"
  },
  "synthesis": {
    "enabled": true,
    "llm_model": null,
    "system_prompt": "You are a research analyst. Answer using only the provided context."
  }
}
```

**Output:**
```json
{
  "success": true,
  "context_window": "string (assembled from chunks)",
  "chunks_used": 0,
  "tokens_used": 0,
  "synthesis": "string|null",
  "sources": [{"url": "...", "relevance_score": 0.9}]
}
```

---

### CATEGORY F: MANAGEMENT & UTILITIES

#### `list_jobs`
**Input:**
```json
{
  "namespace": "string|null (all if null)",
  "status": "string|null",
  "job_type": "string|null",
  "limit": 50,
  "offset": 0,
  "sort_by": "created_at|completed_at|bytes_storage",
  "sort_order": "desc|asc"
}
```

**Output:** Array of job summaries.

---

#### `get_storage_stats`
**Input:** `{"namespace": "string|null"}`
**Output:**
```json
{
  "namespace": "string",
  "total_jobs": 0,
  "total_bytes": 0,
  "total_chunks": 0,
  "jobs_by_type": {"crawl": 0, "fetch": 0},
  "oldest_job": "ISO8601"
}
```

---

#### `health_check`
**Output:**
```json
{
  "status": "healthy|degraded",
  "services": {
    "postgres": "ok",
    "redis": "ok",
    "minio": "ok",
    "chroma": "ok",
    "ollama": "ok"
  },
  "workers_active": 0,
  "queue_depth": 0,
  "storage_pressure": false
}
```

---

## 7. JOB LIFECYCLE & STATE MACHINE

```
[Agent] --start_job--> [PENDING]
                           |
                           | Worker picks up
                           v
                       [QUEUED] -- Redis BRPOP --> [RUNNING]
                           |                            |
                           | pause                      | progress update
                           v                            v
                       [PAUSED]                   [ Postgres + Redis Pub ]
                           |                            |
                           | resume                     | complete / fail
                           v                            v
                       [RUNNING] ----------------> [COMPLETED / FAILED]
                           |                            |
                           | cancel                     |
                           v                            v
                       [CANCELLED]              [Auto-cleanup if TTL set]
```

### 7.1 Worker Execution Loop

```python
# Pseudocode for worker
while True:
    job = redis.blpop("mcp:queue:pending", timeout=5)
    if not job: continue

    job_id = job["job_id"]
    config = load_from_postgres(job_id)

    # Claim job
    redis.hset("mcp:queue:running", job_id, worker_id)
    update_postgres(job_id, status="running", started_at=now())

    try:
        if config["job_type"] == "crawl":
            run_crawl(job_id, config)
        elif config["job_type"] == "fetch":
            run_fetch(job_id, config)
        elif config["job_type"] == "browser_session":
            run_browser_session(job_id, config)
        elif config["job_type"] == "embed":
            run_embedding(job_id, config)

        update_postgres(job_id, status="completed", completed_at=now())

        # Notify
        redis.publish("mcp:events:" + config["namespace"], 
                     json.dumps({"event": "job_complete", "job_id": job_id}))

    except Exception as e:
        update_postgres(job_id, status="failed", 
                       error_log=append_error(job_id, str(e)))
        redis.lpush("mcp:queue:failed", job_id)

    finally:
        redis.hdel("mcp:queue:running", job_id)
```

### 7.2 Streaming Writes

The worker must **never accumulate pages in memory**. Pattern:

```python
async for page in crawler.arun(url):
    # 1. Write raw to MinIO immediately
    minio.put_object(prefix + "/raw/pages/" + uuid + ".html", page.html)

    # 2. Write processed markdown
    minio.put_object(prefix + "/processed/pages/" + uuid + ".md", page.markdown)

    # 3. Update Postgres counter
    increment_pages_done(job_id)

    # 4. Flush from memory
    del page.html
    del page.markdown

    # 5. Check for cancellation
    if is_cancelled(job_id):
        break
```

---

## 8. STORAGE & NAMESPACE DESIGN

### 8.1 Namespace Isolation Strategy

Namespaces are **logical partitions**, not physical servers. Every tool accepts `namespace`.

**Default Namespaces:**
- `default` — Fallback for unconfigured agents.
- `agent_hermes` — Your normal agent's scratch space.
- `agent_deep_research` — Heavy research agent's workspace.
- `project_leads` — Sales/lead extraction projects.
- `quick_cache` — Short-lived fetches (auto-TTL).

**Namespace Rules:**
- A job in `agent_hermes` cannot read `agent_deep_research` data unless explicitly granted.
- Chroma collections are prefixed: `research_agent_hermes`, `research_project_leads`.
- Storage quotas can be enforced per namespace (optional future feature).

### 8.2 Storage Lifecycle

| Stage | Location | Retention |
|-------|----------|-----------|
| Raw HTML | MinIO `raw/pages/` | Until job deleted |
| Processed MD | MinIO `processed/pages/` | Until job deleted |
| Chunks | MinIO `chunks/` + Chroma DB | Until job deleted |
| Screenshots | MinIO `raw/pages/*.png` | Until job deleted |
| Session State | MinIO `sessions/` + Redis TTL | 30 min idle, then archived |
| Job Metadata | Postgres | Until job deleted |
| Quick Cache | MinIO `quick_cache/` | Configurable TTL (default 5 min) |

### 8.3 Cleanup Policy

```python
# Background janitor (optional)
def cleanup_expired():
    expired = postgres.query("""
        SELECT id, namespace, minio_prefix 
        FROM jobs 
        WHERE retention_days > 0 
        AND created_at < NOW() - INTERVAL '1 day' * retention_days
    """)
    for job in expired:
        minio.remove_recursive(job.minio_prefix)
        chroma.delete_where(job_id=job.id)
        postgres.execute("DELETE FROM jobs WHERE id = %s", (job.id,))
```

---

## 9. RAG & EMBEDDING PIPELINE (EmbedGemma4 300M)

### 9.1 Chunking Strategy

**Tokenizer:** Use `tiktoken` (cl100k_base) or HuggingFace tokenizer matching Gemma's vocabulary.

**Algorithm:**
1. Split by markdown headers (`#`, `##`) first — preserves structure.
2. If chunk still >512 tokens, split by paragraphs.
3. If still too large, split by sentences.
4. Apply overlap: last 50 tokens of previous chunk prepended to next chunk.

**Metadata per chunk:**
```json
{
  "job_id": "uuid",
  "source_url": "https://...",
  "source_title": "...",
  "chunk_index": 42,
  "header_path": "Section 3 > Subsection A",
  "token_count": 512,
  "word_count": 380,
  "position": 0.65
}
```

### 9.2 Embedding Worker

```python
async def embed_job(job_id, config):
    chunks = load_chunks_from_minio(job_id)
    collection = chroma.get_or_create_collection("research_" + namespace)

    batch_size = config.get("batch_size", 32)

    for i in range(0, len(chunks), batch_size):
        batch = chunks[i:i+batch_size]
        texts = [c.text for c in batch]

        # Call Ollama embedding endpoint
        response = await ollama.embed(
            model=config["model"],  # "embed-gemma:300m"
            input=texts
        )

        vectors = response.embeddings

        collection.add(
            ids=[c.id for c in batch],
            embeddings=vectors,
            documents=texts,
            metadatas=[c.metadata for c in batch]
        )

        # Progress update
        update_embed_progress(job_id, i + len(batch))
```

### 9.3 Query Pipeline

```python
async def query_index(namespace, job_ids, query, top_k=10):
    collection = chroma.get_collection("research_" + namespace)

    # Embed query using same model
    query_vector = await ollama.embed(
        model="embed-gemma:300m",
        input=[query]
    )

    # Build where-filter if job_ids specified
    where_clause = {"job_id": {"$in": job_ids}} if job_ids else None

    results = collection.query(
        query_embeddings=query_vector.embeddings,
        n_results=top_k,
        where=where_clause,
        include=["documents", "metadatas", "distances"]
    )

    return format_results(results)
```

### 9.4 Multi-Job RAG

When an agent queries across multiple jobs (e.g., `job_ids=[a,b,c]`):
1. Chroma filters by `job_id IN [...]`.
2. Results ranked by cosine similarity.
3. Agent receives chunks from all jobs interleaved by relevance.
4. No job data is loaded into agent context — only top-K chunks.

---

## 10. AGENT CONFIGURATION PROFILES

This section is **not MCP code**. It is documentation for how you configure different agents to use the same MCP differently.

### 10.1 Normal Agent (Hermes) — Quick Lookup

**System Prompt Addition:**
```
You have access to a universal research backend. For quick questions:
1. Use fetch_page(url) for single sources.
2. If the answer is not in the first 50KB, ask the user if they want a deeper crawl.
3. Never start crawl jobs unless explicitly asked for comprehensive research.
```

**Typical Tool Sequence:**
```
fetch_page(url) -> direct answer
```

### 10.2 Deep Research Agent — Heavy Research

**System Prompt Addition:**
```
You are a deep research agent. Your workflow:
1. start_crawl_job(seeds, max_depth=3, max_pages=0, auto_chunk=true, auto_embed=true)
2. Poll job_status() every 30s until completed.
3. Once embedded, use query_index() to answer specific questions.
4. Use extract_entities() to build structured datasets.
5. Synthesize findings. Cite sources by URL.
```

**Typical Tool Sequence:**
```
start_crawl_job() -> poll -> embed_job() -> query_index() -> extract_entities() -> rag_query()
```

### 10.3 Sales Tool — Lead Extraction

**System Prompt Addition:**
```
You are a lead extraction specialist. Your workflow:
1. start_crawl_job(seeds, depth=1, same_domain_only=false)
2. When complete, call extract_entities(entity_types=["email","company","person","phone"])
3. Return results as structured table.
4. If leads are insufficient, ask to increase depth or add seed URLs.
```

**Typical Tool Sequence:**
```
start_crawl_job() -> extract_entities() -> get results as CSV pointer
```

---

## 11. IMPLEMENTATION GUIDE FOR BUILDERS

### 11.1 File Structure

```
research-mcp/
├── docker-compose.yml
├── mcp/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── server.py              # FastMCP app, tool definitions
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── fetch.py
│   │   ├── crawl.py
│   │   ├── browser.py
│   │   ├── extract.py
│   │   ├── rag.py
│   │   └── manage.py
│   ├── models/
│   │   ├── __init__.py
│   │   ├── schemas.py         # Pydantic models for all inputs/outputs
│   │   └── database.py        # Postgres connection, SQLAlchemy models
│   └── services/
│       ├── __init__.py
│       ├── storage.py         # MinIO client wrapper
│       ├── queue.py           # Redis client wrapper
│       ├── embedder.py        # Ollama / sentence-transformers wrapper
│       └── chroma_client.py   # ChromaDB wrapper
├── worker/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── worker.py              # Main worker loop
│   ├── processors/
│   │   ├── __init__.py
│   │   ├── crawl_processor.py
│   │   ├── fetch_processor.py
│   │   ├── browser_processor.py
│   │   └── embed_processor.py
│   └── utils/
│       ├── __init__.py
│       └── stream_writer.py   # MinIO streaming utilities
└── init.sql                   # PostgreSQL schema
```

### 11.2 Critical Implementation Notes

**A. MCP Transport**
- Use HTTP/SSE, not stdio. The MCP server runs as a service.
- Endpoint: `POST /messages` for tool calls.
- Endpoint: `GET /sse` for server-to-client events (job completion notifications).

**B. crawl4ai Integration**
- Use `AsyncWebCrawler` with `BrowserConfig` and `CrawlerRunConfig`.
- Pass all browser parameters directly from agent input to crawl4ai — no hardcoded overrides.
- Playwright browsers must be installed in the worker Docker image:
  ```dockerfile
  RUN playwright install chromium firefox webkit
  ```

**C. Memory Management**
- Workers must run with a memory limit (Docker `mem_limit: 2g`).
- If a worker exceeds memory, it should gracefully save progress and exit.
- Use Python generators for all crawl iterations.

**D. Error Resilience**
- Network errors during crawl: log to `error_log`, skip page, continue.
- Playwright crashes: restart browser context, retry once, then fail page.
- Ollama unavailable: fallback to CPU sentence-transformers with a smaller model.

**E. Concurrency**
- Postgres connections pooled (PgBouncer optional).
- Redis single-threaded but async-safe.
- MinIO supports concurrent writes natively.
- Chroma: one collection per namespace to avoid locking issues.

### 11.3 Environment Variables

```env
# Core
MCP_PORT=3001
LOG_LEVEL=info

# Redis
REDIS_URL=redis://redis:6379
REDIS_QUEUE_KEY=mcp:queue:pending

# Postgres
POSTGRES_URL=postgresql://postgres:postgres@postgres:5432/mcp

# MinIO
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET=research
MINIO_SECURE=false

# Chroma
CHROMA_HOST=chroma
CHROMA_PORT=8000

# Ollama / Embedding
OLLAMA_HOST=http://ollama:11434
DEFAULT_EMBED_MODEL=embed-gemma:300m
EMBED_BATCH_SIZE=32
EMBED_FALLBACK_MODEL=all-MiniLM-L6-v2

# Workers
WORKER_POLL_INTERVAL=5
WORKER_MAX_JOBS_CONCURRENT=1
WORKER_MEMORY_LIMIT_MB=2048
```

---

## 12. OPERATIONS & SCALING

### 12.1 Monitoring

**Metrics to expose (Prometheus optional):**
- `mcp_jobs_total` (by status, type, namespace)
- `mcp_queue_depth`
- `mcp_workers_active`
- `mcp_storage_bytes` (by namespace)
- `mcp_embedding_latency_seconds`
- `mcp_crawl_pages_per_second`

**Health Check:**
- `GET /health` checks all downstream services.
- If Chroma is down, MCP returns `degraded` but still accepts fetch jobs.
- If Redis is down, MCP returns `unhealthy` and rejects new jobs.

### 12.2 Scaling Workers

```bash
# Scale from 2 to 10 workers
docker-compose up -d --scale worker=10

# Or in Swarm/Kubernetes:
# Set worker replicas based on queue depth metric
# HPA: scale when queue_depth > 20 per worker
```

**Worker Specialization (Future):**
- Label workers by capability: `browser`, `embed`, `crawl`.
- Router pushes jobs to appropriate worker queues.

### 12.3 Backup & Disaster Recovery

- **Postgres:** Daily `pg_dump` to MinIO.
- **Chroma:** Collection snapshots to MinIO `backups/chroma/`.
- **MinIO:** Enable versioning on `research` bucket.
- **Redis:** AOF persistence for queue durability.

---

## 13. SECURITY & ACCESS CONTROL

### 13.1 Current Scope (Single Tenant)

This v1.0 is designed for **single-tenant, self-hosted** use. Namespaces provide logical isolation, not cryptographic security.

### 13.2 Future Hardening

- API Key per namespace (middleware layer).
- MinIO bucket policies per namespace.
- Proxy authentication for sensitive crawls.
- Network isolation: Workers in separate VLAN if needed.

---

## 14. APPENDIX

### 14.1 Complete Tool Count

| Category | Tool | Sync/Async |
|----------|------|------------|
| Direct | fetch_page | Sync |
| Jobs | start_crawl_job | Async |
| Jobs | job_status | Sync |
| Jobs | job_results | Sync |
| Jobs | cancel_job | Sync |
| Jobs | delete_job | Sync |
| Browser | browser_session_create | Sync |
| Browser | browser_navigate | Sync |
| Browser | browser_interact | Sync |
| Browser | browser_extract | Sync |
| Browser | browser_screenshot | Sync |
| Browser | browser_close | Sync |
| Process | extract_structured | Async |
| Process | extract_entities | Async |
| Process | convert_document | Async |
| RAG | embed_job | Async |
| RAG | query_index | Sync |
| RAG | get_chunk | Sync |
| RAG | rag_query | Sync |
| Manage | list_jobs | Sync |
| Manage | get_storage_stats | Sync |
| Manage | health_check | Sync |

**Total: 22 tools.**

### 14.2 Decision Matrix: When to Use Which Tool

| Agent Need | Tool(s) |
|-----------|---------|
| "Check this one page" | `fetch_page` |
| "Research everything about X" | `start_crawl_job` -> `embed_job` -> `query_index` |
| "Find me emails on these sites" | `start_crawl_job` -> `extract_entities` |
| "Login and click through" | `browser_session_create` -> `browser_navigate` -> `browser_interact` |
| "Read this PDF" | `convert_document` -> `query_index` |
| "What did we find?" | `job_status` -> `job_results` |
| "Answer from my last 3 crawls" | `query_index(job_ids=[a,b,c])` |
| "Give me a summary" | `rag_query` |

### 14.3 Glossary

- **Namespace:** Logical partition isolating one agent/project's data.
- **Job:** A single unit of async work tracked by the system.
- **Item:** A file/page produced within a job.
- **Chunk:** A text segment (<=512 tokens) ready for embedding.
- **Collection:** A ChromaDB vector container, one per namespace.
- **Pointer:** A MinIO S3 path or job_id referencing stored data.

---

## 15. BUILD CHECKLIST FOR AI AGENTS

When building this system, verify:

- [ ] All 22 tools are exposed via FastMCP with exact schemas above.
- [ ] No tool hardcodes `max_pages`, `max_depth`, or `max_bytes` limits.
- [ ] `start_crawl_job` returns immediately; never waits for completion.
- [ ] Workers stream-write to MinIO; memory stays flat during 10K page crawls.
- [ ] `fetch_page` returns data directly for small payloads but stores large ones.
- [ ] `query_index` never returns more than `top_k` chunks; agent never sees bulk data.
- [ ] `embed_job` uses `embed-gemma:300m` via Ollama with 512-token chunks.
- [ ] Namespaces are enforced in MinIO prefixes, Chroma collections, and Postgres queries.
- [ ] Browser sessions are isolated by `session_id` and expire with TTL.
- [ ] Docker Compose starts all 6 services with one command.
- [ ] Health check endpoint verifies all downstream services.
- [ ] Error handling allows crawls to skip failed pages and continue.

---

**Document Version:** 1.0  
**Author:** Lucidient Systems  
**Target Builders:** AI Agent Team (kimi k2.6 / opencode)  
**Status:** Ready for Implementation
