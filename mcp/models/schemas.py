"""
Lucidient Research MCP v1.0 - Pydantic v2 Schemas for All 22 Tools

Every input/output model exactly matches the spec in section 6.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

# ============================================================================
# Shared / Reusable Components
# ============================================================================

class BrowserConfig(BaseModel):
    headless: bool = True
    browser_type: str = "chromium"  # chromium|firefox|webkit
    viewport_width: int = 1280
    viewport_height: int = 720
    user_agent: Optional[str] = None
    extra_headers: Dict[str, str] = Field(default_factory=dict)
    proxy: Optional[str] = None


class CrawlConfig(BaseModel):
    wait_for_selector: Optional[str] = None
    wait_for_timeout: int = 5000
    js_code: Optional[str] = None
    word_count_threshold: int = 5
    light_mode: bool = False
    text_mode: bool = False
    cache_mode: str = "enabled"  # enabled|disabled|bypass


class ExtractionConfig(BaseModel):
    schema: Optional[Dict[str, Any]] = None
    strategy: str = "none"  # llm|css|regex|none


class StorageConfig(BaseModel):
    store_raw: bool = False
    store_processed: bool = True
    ttl_seconds: int = 300


# ============================================================================
# CATEGORY A: DIRECT FETCH
# ============================================================================

class FetchPageInput(BaseModel):
    url: str
    namespace: str = "default"
    output_formats: List[str] = Field(default_factory=lambda: ["markdown", "html", "links"])
    browser_config: BrowserConfig = Field(default_factory=BrowserConfig)
    crawl_config: CrawlConfig = Field(default_factory=CrawlConfig)
    extraction: ExtractionConfig = Field(default_factory=ExtractionConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)


class FetchPageData(BaseModel):
    url: str
    title: str = ""
    markdown: str = ""
    html_length: int = 0
    links: List[str] = Field(default_factory=list)
    screenshot_base64: Optional[str] = None


class FetchPageStorage(BaseModel):
    bucket: str = ""
    prefix: Optional[str] = None


class FetchPageMetadata(BaseModel):
    fetch_time_ms: int = 0
    word_count: int = 0
    timestamp: str = ""


class FetchPageOutput(BaseModel):
    success: bool = True
    job_id: Optional[str] = None
    data: FetchPageData = Field(default_factory=FetchPageData)
    storage: FetchPageStorage = Field(default_factory=FetchPageStorage)
    metadata: FetchPageMetadata = Field(default_factory=FetchPageMetadata)


# ============================================================================
# CATEGORY B: ASYNC JOBS
# ============================================================================

class LinkDiscoveryConfig(BaseModel):
    mode: str = "css"  # css|xpath|regex|sitemap
    selector: str = "a[href]"
    attribute: str = "href"


class CrawlBrowserConfig(BaseModel):
    headless: bool = True
    browser_type: str = "chromium"
    viewport_width: int = 1280
    viewport_height: int = 720
    user_agent: Optional[str] = None
    extra_headers: Dict[str, str] = Field(default_factory=dict)
    proxy: Optional[str] = None


class CrawlCrawlConfig(BaseModel):
    word_count_threshold: int = 5
    light_mode: bool = False
    text_mode: bool = False
    cache_mode: str = "enabled"
    wait_for_timeout: int = 5000
    js_code_before: Optional[str] = None
    js_code_after: Optional[str] = None


class CrawlExtractionConfig(BaseModel):
    schema: Optional[Dict[str, Any]] = None
    strategy: str = "none"  # none|css|xpath|regex|llm


class CrawlProcessingConfig(BaseModel):
    auto_chunk: bool = True
    auto_embed: bool = False
    chunk_size: int = 512
    chunk_overlap: int = 50


class CrawlJobConfig(BaseModel):
    max_depth: int = 2
    max_pages: int = 0  # 0 = unlimited
    include_patterns: List[str] = Field(default_factory=list)
    exclude_patterns: List[str] = Field(default_factory=list)
    same_domain_only: bool = True
    subdomains_allowed: bool = False
    link_discovery: LinkDiscoveryConfig = Field(default_factory=LinkDiscoveryConfig)
    browser_config: CrawlBrowserConfig = Field(default_factory=CrawlBrowserConfig)
    crawl_config: CrawlCrawlConfig = Field(default_factory=CrawlCrawlConfig)
    output_formats: List[str] = Field(default_factory=lambda: ["markdown", "html", "screenshot", "links"])
    extraction: CrawlExtractionConfig = Field(default_factory=CrawlExtractionConfig)
    rate_limit_ms: int = 1000
    respect_robots_txt: bool = True
    custom_robots_user_agent: str = "LucidientBot/1.0"


class StartCrawlJobInput(BaseModel):
    namespace: str = "default"
    seeds: List[str]
    config: CrawlJobConfig = Field(default_factory=CrawlJobConfig)
    processing: CrawlProcessingConfig = Field(default_factory=CrawlProcessingConfig)


class StartCrawlJobOutput(BaseModel):
    success: bool = True
    job_id: str = ""
    status: str = "queued"
    namespace: str = ""
    estimated: str = "unknown"
    queue_position: int = 0
    config_hash: str = ""


class JobStatusInput(BaseModel):
    job_id: str


class JobProgress(BaseModel):
    pages_target: int = 0
    pages_done: int = 0
    bytes_processed: int = 0
    bytes_storage: int = 0
    errors_count: int = 0
    depth_current: int = 0
    depth_max: int = 0
    queue_size_remaining: int = 0


class JobTiming(BaseModel):
    created_at: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    duration_seconds: int = 0
    eta_seconds: int = 0


class JobStorage(BaseModel):
    bucket: str = ""
    prefix: str = ""
    files_count: int = 0


class JobStatusOutput(BaseModel):
    success: bool = True
    job_id: str = ""
    status: str = ""  # pending|queued|running|paused|completed|failed|cancelled
    progress: JobProgress = Field(default_factory=JobProgress)
    timing: JobTiming = Field(default_factory=JobTiming)
    storage: JobStorage = Field(default_factory=JobStorage)
    results_ready: bool = False
    indexed: bool = False


class JobResultsInput(BaseModel):
    job_id: str
    offset: int = 0
    limit: int = 50
    filter: Dict[str, Any] = Field(default_factory=dict)


class JobResultItem(BaseModel):
    item_id: str = ""
    item_type: str = ""  # html|markdown|screenshot|structured_json
    source_url: str = ""
    storage_path: str = ""
    word_count: int = 0
    created_at: str = ""
    has_extracted_data: bool = False


class JobResultsOutput(BaseModel):
    success: bool = True
    job_id: str = ""
    total_items: int = 0
    offset: int = 0
    limit: int = 50
    items: List[JobResultItem] = Field(default_factory=list)


class CancelJobInput(BaseModel):
    job_id: str


class CancelJobOutput(BaseModel):
    success: bool = True
    status: str = "cancelled"
    pages_preserved: int = 0


class DeleteJobInput(BaseModel):
    job_id: str
    delete_storage: bool = True


class DeleteJobOutput(BaseModel):
    success: bool = True
    storage_deleted_bytes: int = 0


# ============================================================================
# CATEGORY C: BROWSER AUTOMATION
# ============================================================================

class BrowserSessionStorageConfig(BaseModel):
    persist_cookies: bool = True
    persist_localstorage: bool = True
    session_ttl_minutes: int = 30


class BrowserSessionConfig(BaseModel):
    browser_type: str = "chromium"  # chromium|firefox|webkit
    headless: bool = True
    viewport: Dict[str, int] = Field(default_factory=lambda: {"width": 1280, "height": 720})
    user_agent: Optional[str] = None
    locale: str = "en-US"
    timezone: str = "UTC"
    geolocation: Optional[Dict[str, Any]] = None
    permissions: List[str] = Field(default_factory=list)
    extra_headers: Dict[str, str] = Field(default_factory=dict)
    proxy: Optional[str] = None
    storage_state: Optional[str] = None


class BrowserSessionCreateInput(BaseModel):
    namespace: str = "default"
    config: BrowserSessionConfig = Field(default_factory=BrowserSessionConfig)
    storage: BrowserSessionStorageConfig = Field(default_factory=BrowserSessionStorageConfig)


class BrowserSessionCreateOutput(BaseModel):
    success: bool = True
    session_id: str = ""
    namespace: str = ""
    ws_endpoint: str = ""
    expires_at: str = ""


class BrowserNavigateInput(BaseModel):
    session_id: str
    url: str
    wait_until: str = "load"  # load|domcontentloaded|networkidle|commit
    timeout: int = 30000
    referer: Optional[str] = None


class BrowserNavigateOutput(BaseModel):
    success: bool = True
    url: str = ""
    title: str = ""
    load_time_ms: int = 0
    content_length: int = 0


class BrowserAction(BaseModel):
    type: str  # click|type|select|scroll|wait|upload|keypress
    selector: str
    value: Optional[str] = None
    delay_ms: int = 0
    wait_after_ms: int = 1000


class BrowserInteractInput(BaseModel):
    session_id: str
    actions: List[BrowserAction]
    timeout: int = 30000


class BrowserSnapshot(BaseModel):
    html_length: int = 0
    text_preview: str = ""
    storage_path: str = ""


class BrowserInteractOutput(BaseModel):
    success: bool = True
    actions_completed: int = 0
    final_url: str = ""
    snapshot: BrowserSnapshot = Field(default_factory=BrowserSnapshot)


class BrowserExtractInput(BaseModel):
    session_id: str
    mode: str = "css"  # css|xpath|text|attribute|json_schema|llm
    selector: Optional[str] = None
    attribute: Optional[str] = None
    schema: Optional[Dict[str, Any]] = None
    multiple: bool = True


class BrowserExtractOutput(BaseModel):
    success: bool = True
    results: List[Any] = Field(default_factory=list)
    count: int = 0


class BrowserScreenshotInput(BaseModel):
    session_id: str
    selector: Optional[str] = None
    full_page: bool = False
    clip: Optional[Dict[str, Any]] = None
    type: str = "png"  # png|jpeg
    quality: int = 80


class BrowserScreenshotDimensions(BaseModel):
    width: int = 0
    height: int = 0


class BrowserScreenshotOutput(BaseModel):
    success: bool = True
    base64: str = ""
    storage_path: str = ""
    dimensions: BrowserScreenshotDimensions = Field(default_factory=BrowserScreenshotDimensions)


class BrowserCloseInput(BaseModel):
    session_id: str
    save_state: bool = True


class BrowserCloseOutput(BaseModel):
    success: bool = True
    state_saved_to: str = ""


# ============================================================================
# CATEGORY D: EXTRACTION & PROCESSING
# ============================================================================

class ExtractStructuredTarget(BaseModel):
    scope: str = "all"  # all|last_n|specific_items
    item_ids: List[str] = Field(default_factory=list)
    last_n: int = 0


class ExtractStructuredExtraction(BaseModel):
    strategy: str = "css"  # css|xpath|regex|json_schema|llm
    schema: Dict[str, Any] = Field(default_factory=dict)
    css_selector: Optional[str] = None
    regex_pattern: Optional[str] = None
    llm_prompt: Optional[str] = None
    llm_model: Optional[str] = None


class ExtractStructuredOutputConfig(BaseModel):
    format: str = "json"  # json|csv
    store_results: bool = True
    deduplicate: bool = True


class ExtractStructuredInput(BaseModel):
    job_id: str
    target: ExtractStructuredTarget = Field(default_factory=ExtractStructuredTarget)
    extraction: ExtractStructuredExtraction = Field(default_factory=ExtractStructuredExtraction)
    output: ExtractStructuredOutputConfig = Field(default_factory=ExtractStructuredOutputConfig)


class ExtractStructuredOutput(BaseModel):
    success: bool = True
    job_id: str = ""
    extraction_job_id: str = ""
    records_found: int = 0
    records_unique: int = 0
    storage_path: str = ""
    preview: List[Dict[str, Any]] = Field(default_factory=list)


class ExtractEntitiesInput(BaseModel):
    job_id: str
    entity_types: List[str] = Field(default_factory=lambda: ["email", "phone", "company", "person", "price", "url"])
    confidence_threshold: float = 0.7
    store_in_db: bool = True


class EntityRecord(BaseModel):
    value: str = ""
    context: str = ""
    source_url: str = ""
    confidence: float = 1.0


class ExtractEntitiesOutput(BaseModel):
    success: bool = True
    entities: Dict[str, List[EntityRecord]] = Field(default_factory=dict)
    total_found: int = 0
    storage_path: str = ""


class ConvertDocumentSource(BaseModel):
    type: str = "url"  # url|base64|minio_path
    value: str


class ConvertDocumentInput(BaseModel):
    namespace: str = "default"
    source: ConvertDocumentSource
    filename: str
    output_formats: List[str] = Field(default_factory=lambda: ["markdown", "text", "structured"])
    auto_chunk: bool = True
    auto_embed: bool = False


class ConvertDocumentOutput(BaseModel):
    success: bool = True
    job_id: str = ""
    pages_converted: int = 0
    storage_path: str = ""
    markdown_preview: str = ""


# ============================================================================
# CATEGORY E: RAG & VECTOR QUERY
# ============================================================================

class EmbedJobConfig(BaseModel):
    chunk_size: int = 512
    chunk_overlap: int = 50
    model: str = "embed-gemma:300m"
    embedding_provider: str = "ollama"  # ollama|sentence_transformers
    batch_size: int = 32
    skip_existing: bool = True


class EmbedJobTarget(BaseModel):
    scope: str = "all"  # all|markdown_only|structured_only
    item_ids: List[str] = Field(default_factory=list)


class EmbedJobInput(BaseModel):
    job_id: str
    config: EmbedJobConfig = Field(default_factory=EmbedJobConfig)
    target: EmbedJobTarget = Field(default_factory=EmbedJobTarget)


class EmbedJobOutput(BaseModel):
    success: bool = True
    job_id: str = ""
    chunks_created: int = 0
    chunks_embedded: int = 0
    vectors_dimension: int = 768
    collection_name: str = ""
    duration_seconds: int = 0
    storage_used_bytes: int = 0


class QueryFilters(BaseModel):
    source_url_pattern: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    job_types: List[str] = Field(default_factory=lambda: ["crawl", "fetch"])


class QueryRetrievalConfig(BaseModel):
    top_k: int = 10
    min_score: float = 0.0
    include_metadata: bool = True
    rerank: bool = False


class QueryOutputConfig(BaseModel):
    include_text: bool = True
    max_text_length: int = 2000
    include_source_url: bool = True


class QueryIndexInput(BaseModel):
    namespace: str = "default"
    job_ids: List[str] = Field(default_factory=list)
    query: str
    filters: QueryFilters = Field(default_factory=QueryFilters)
    retrieval: QueryRetrievalConfig = Field(default_factory=QueryRetrievalConfig)
    output: QueryOutputConfig = Field(default_factory=QueryOutputConfig)


class QueryResult(BaseModel):
    chunk_id: str = ""
    job_id: str = ""
    source_url: str = ""
    text: str = ""
    score: float = 0.0
    metadata: Dict[str, Any] = Field(default_factory=dict)


class QueryIndexOutput(BaseModel):
    success: bool = True
    query: str = ""
    results: List[QueryResult] = Field(default_factory=list)
    total_found: int = 0
    query_time_ms: int = 0


class GetChunkInput(BaseModel):
    chunk_id: str
    include_adjacent: int = 2


class GetChunkOutput(BaseModel):
    success: bool = True
    chunk: QueryResult = Field(default_factory=QueryResult)
    adjacent_chunks: List[QueryResult] = Field(default_factory=list)


class RAGRetrievalConfig(BaseModel):
    top_k: int = 20
    max_context_tokens: int = 8000
    context_strategy: str = "concatenate"  # concatenate|hierarchical|map_reduce


class RAGSynthesisConfig(BaseModel):
    enabled: bool = True
    llm_model: Optional[str] = None
    system_prompt: str = "You are a research analyst. Answer using only the provided context."


class RAGQueryInput(BaseModel):
    namespace: str = "default"
    job_ids: List[str] = Field(default_factory=list)
    query: str
    retrieval: RAGRetrievalConfig = Field(default_factory=RAGRetrievalConfig)
    synthesis: RAGSynthesisConfig = Field(default_factory=RAGSynthesisConfig)


class RAGSource(BaseModel):
    url: str = ""
    relevance_score: float = 0.0


class RAGQueryOutput(BaseModel):
    success: bool = True
    context_window: str = ""
    chunks_used: int = 0
    tokens_used: int = 0
    synthesis: Optional[str] = None
    sources: List[RAGSource] = Field(default_factory=list)


# ============================================================================
# CATEGORY F: MANAGEMENT & UTILITIES
# ============================================================================

class ListJobsInput(BaseModel):
    namespace: Optional[str] = None  # null = all
    status: Optional[str] = None
    job_type: Optional[str] = None
    limit: int = 50
    offset: int = 0
    sort_by: str = "created_at"  # created_at|completed_at|bytes_storage
    sort_order: str = "desc"  # desc|asc


class JobSummary(BaseModel):
    job_id: str = ""
    namespace: str = ""
    job_type: str = ""
    status: str = ""
    pages_target: int = 0
    pages_done: int = 0
    created_at: str = ""
    completed_at: Optional[str] = None


class ListJobsOutput(BaseModel):
    success: bool = True
    total: int = 0
    offset: int = 0
    limit: int = 50
    jobs: List[JobSummary] = Field(default_factory=list)


class GetStorageStatsInput(BaseModel):
    namespace: Optional[str] = None


class GetStorageStatsOutput(BaseModel):
    namespace: str = ""
    total_jobs: int = 0
    total_bytes: int = 0
    total_chunks: int = 0
    jobs_by_type: Dict[str, int] = Field(default_factory=dict)
    oldest_job: Optional[str] = None


class HealthCheckServiceStatus(BaseModel):
    status: str = "ok"  # ok|degraded|down


class HealthCheckOutput(BaseModel):
    status: str = "healthy"  # healthy|degraded
    services: Dict[str, str] = Field(default_factory=dict)
    workers_active: int = 0
    queue_depth: int = 0
    storage_pressure: bool = False
