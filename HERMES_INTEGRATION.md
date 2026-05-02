# Lucidient Research MCP — Hermes Integration Complete

## What Was Done

### 1. MCP Server Connected to Hermes

Updated `/home/ubuntu/.hermes/config.yaml`:

```yaml
mcp_servers:
  research-gateway:
    url: http://localhost:3001/sse
    enabled: true
```

The research-gateway MCP server now points to the Lucidient Research MCP at port 3001 (instead of the old port 8000).

### 2. Research Skill Created

Created `/home/ubuntu/.hermes/skills/research/lucidient-research/SKILL.md`

This skill teaches Hermes:
- **Tool Decision Matrix**: Which tool to use for each research need
- **3 Standard Workflows**:
  - Quick Lookup: `fetch_page()` for single pages
  - Deep Research: `start_crawl_job()` → `embed_job()` → `query_index()`
  - Lead Extraction: `start_crawl_job()` → `extract_entities()`
- **Namespace Rules**: Always use `namespace="agent_hermes"`
- **Zero Limits Philosophy**: `max_pages=0` = unlimited
- **Error Handling**: Fallbacks, timeouts, graceful degradation
- **Data Lifecycle**: Where data lives and how long it persists

### 3. How Hermes Now Uses the MCP

When Hermes needs to perform research, it will:

1. **Check the skill** — Hermes loads the `lucidient-research` skill which provides context on all 22 tools
2. **Choose the right tool** — Based on the user's request, Hermes selects the appropriate tool:
   - Quick question → `fetch_page`
   - Deep research → `start_crawl_job` + polling + embedding + querying
   - Lead extraction → `start_crawl_job` + `extract_entities`
   - Browser automation → `browser_session_create` + interactions
3. **Execute via MCP** — Hermes calls the tool through the research-gateway MCP connection
4. **Handle async jobs** — For crawl jobs, Hermes polls `job_status` every 30s
5. **Never hold bulk data** — Hermes receives `job_id` and pointers, not raw data

### 4. Next Steps to Activate

**Restart Hermes** to pick up the new MCP configuration:

```bash
hermes restart
```

Or if running in a different mode, reload the configuration.

### 5. Verify Connection

Once Hermes is running, verify the MCP connection:

```bash
# Check if the MCP server is reachable
curl http://localhost:3001/health

# The response should show:
# {
#   "status": "healthy",
#   "services": {
#     "postgres": "ok",
#     "redis": "ok",
#     "minio": "ok",
#     "chroma": "ok",
#     "ollama": "ok"
#   }
# }
```

### 6. Test with Hermes

Ask Hermes to perform research:

> "Hermes, research everything about quantum computing advances in 2024. Do a deep crawl of https://example-quantum-site.com and find me the key papers and breakthroughs."

Hermes should:
1. Use `start_crawl_job` with `max_depth=3, max_pages=0`
2. Poll `job_status` every 30s
3. Call `embed_job` when complete
4. Use `query_index` to find relevant papers
5. Synthesize findings with source URLs

## Files Modified

| File | Change |
|------|--------|
| `/home/ubuntu/.hermes/config.yaml` | Updated research-gateway URL to `http://localhost:3001/sse` |
| `/home/ubuntu/.hermes/skills/research/lucidient-research/SKILL.md` | New skill teaching Hermes all 22 tools |

## Architecture Reminder

```
Hermes Agent → FastMCP (port 3001) → Redis Queue → Worker Pool
                   ↓                      ↓
               Postgres               MinIO (S3)
               (Metadata)             (Storage)
                   ↓                      ↓
               ChromaDB               Ollama
               (Vectors)              (Embeddings)
```

All 6 infrastructure services must be running:
```bash
cd /home/ubuntu/Scrapp-MCP
docker compose up -d
```

## Important Notes

- **Namespace**: Hermes will use `agent_hermes` namespace by default
- **Async Jobs**: Crawl jobs return immediately. Hermes polls for completion.
- **Memory Safety**: Workers stream directly to MinIO. Even 10K page crawls stay flat in memory.
- **Fallbacks**: If Ollama is down, embeddings fall back to sentence-transformers automatically.
- **Storage**: All data is isolated by namespace. `agent_hermes` data is separate from other agents.
