# Lucidient Research MCP — Hermes Integration Summary

## Connection Established

### 1. MCP Server Connected to Hermes

**Updated**: `/home/ubuntu/.hermes/config.yaml`

The `research-gateway` MCP server now points to the Lucidient Research MCP:

```yaml
mcp_servers:
  research-gateway:
    url: http://localhost:3001/sse
    enabled: true
```

**Previous**: `http://localhost:8000/mcp`  
**New**: `http://localhost:3001/sse`

### 2. Research Skill Created

**Created**: `/home/ubuntu/.hermes/skills/research/lucidient-research/SKILL.md`

This skill teaches Hermes how to use all 22 tools in the Lucidient Research MCP, including:

- **Tool Decision Matrix**: Which tool to use for each research need
- **3 Standard Workflows**:
  1. **Quick Lookup**: `fetch_page()` for single pages
  2. **Deep Research**: `start_crawl_job()` → poll → `embed_job()` → `query_index()`
  3. **Lead Extraction**: `start_crawl_job()` → `extract_entities()`
- **Namespace Rules**: Always use `"agent_hermes"`
- **Zero Limits Philosophy**: `max_pages=0` = unlimited
- **Error Handling**: Fallbacks, timeouts, graceful degradation

### 3. Infrastructure Running

All 5 infrastructure services are active:

```bash
$ docker compose ps

NAME                    STATUS         PORTS
scrapp-mcp-chroma-1     Up 9 seconds   0.0.0.0:8000->8000/tcp
scrapp-mcp-minio-1      Up 9 seconds   0.0.0.0:9000-9001->9000-9001/tcp
scrapp-mcp-ollama-1     Up 9 seconds   
scrapp-mcp-postgres-1   Up 9 seconds   0.0.0.0:5433->5432/tcp
scrapp-mcp-redis-1      Up 9 seconds   
```

## How Hermes Now Uses the MCP

### For Quick Questions (Default)
```
User: "What does example.com say about X?"
Hermes: fetch_page("https://example.com") → direct answer
```

### For Deep Research
```
User: "Research everything about quantum computing"
Hermes: 
  1. start_crawl_job(seeds=["https://quantum-site.com"], max_depth=3, max_pages=0)
  2. Poll job_status() every 30s
  3. embed_job() when complete
  4. query_index("key breakthroughs") → synthesize
```

### For Lead Extraction
```
User: "Find emails and companies from these sites"
Hermes:
  1. start_crawl_job(seeds=[...], depth=1)
  2. extract_entities(types=["email", "company", "person"])
  3. Return structured table
```

## Key Rules Hermes Follows

1. **Always uses `namespace="agent_hermes"`** — Data isolation
2. **Never waits for async jobs** — Polls instead
3. **Never holds bulk data** — Holds `job_id` + pointers
4. **Respects rate limits** — Default 1000ms between requests
5. **Streams to MinIO** — Memory stays flat even for 10K pages

## Restart Hermes

To activate the new MCP connection:

```bash
hermes restart
```

Or reload configuration if running.

## Architecture

```
Hermes Agent → FastMCP (port 3001) → Redis Queue → Worker Pool
                   ↓                      ↓
               Postgres               MinIO (S3)
               (Metadata)             (Storage)
                   ↓                      ↓
               ChromaDB               Ollama
               (Vectors)              (Embeddings)
```

## Files Modified/Created

| File | Action |
|------|--------|
| `/home/ubuntu/.hermes/config.yaml` | Updated research-gateway URL |
| `/home/ubuntu/.hermes/skills/research/lucidient-research/SKILL.md` | **New** — Complete research skill |
| `/home/ubuntu/Scrapp-MCP/HERMES_INTEGRATION.md` | **New** — Integration documentation |

## Next Steps

1. ✅ Build MCP server and infrastructure
2. ✅ Connect Hermes to MCP via config.yaml
3. ✅ Create research skill for Hermes
4. ⏳ Start MCP router container (`docker compose up -d mcp-router`)
5. ⏳ Start worker containers (`docker compose up -d worker`)
6. ⏳ Restart Hermes to pick up new config
7. ⏳ Test with a real research query

## Important

The MCP router and worker containers need to be built from Dockerfiles. The infrastructure services are running, but the application containers require building:

```bash
cd /home/ubuntu/Scrapp-MCP
# This will take time (installs Python deps + Playwright browsers)
docker compose up -d mcp-router worker
```

The worker container especially takes time because it downloads Chromium, Firefox, and WebKit for Playwright.
