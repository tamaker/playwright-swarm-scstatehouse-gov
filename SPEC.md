# SC Statehouse Playwright Swarm Crawler - Specification

## Overview
A Python/Playwright-based link checker that launches a configurable swarm of browser instances to crawl www.scstatehouse.gov, detecting broken links and producing detailed reports with historical tracking.

## Architecture

### Components
1. **Orchestrator** (`main.py`) - Entry point that loads config, launches browsers, distributes work, handles shutdown
2. **Coordinator** (`crawler/coordinator.py`) - Shared state manager with atomic URL deduplication via asyncio.Lock
3. **Worker** (`crawler/worker.py`) - Individual browser instance that navigates pages and extracts links
4. **Reporter** (`crawler/reporter.py`) - Generates JSON reports, human-readable summaries, and persistent history
5. **Errors** (`crawler/errors.py`) - Error classification dataclasses and categorization logic

### Concurrency Model
- Single asyncio event loop with N concurrent coroutine workers
- Each worker owns a BrowserContext + Page (no sharing)
- Coordinator's `claim_url()` uses asyncio.Lock for atomic dedup
- Workers maintain local queues seeded via round-robin from homepage links

### Crawl Strategy
1. Homepage is fetched once to extract seed links
2. Seeds are distributed round-robin across workers
3. Each worker navigates its seed, extracts links, adds internal links to local queue
4. External links get HEAD-checked only (not followed deeper)
5. Workers continue until queue is empty or max_depth reached
6. `claim_url()` prevents any URL from being visited twice across all workers

## Configuration (`config.yaml`)

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| base_url | string | https://www.scstatehouse.gov | Starting URL |
| browser_instances | int | 5 | Number of concurrent browser workers |
| headless | bool | true | Run browsers without GUI |
| max_depth | int | 10 | Maximum navigation depth from seed |
| navigation_timeout | int | 30000 | Page load timeout in ms |
| request_timeout | int | 15000 | HEAD request timeout in ms |
| page_delay | int | 500 | Politeness delay between navigations in ms |
| browser_type | string | chromium | Browser engine: chromium, firefox, webkit |
| user_agent | string | SCStatehouseCrawler/1.0 | Custom user agent string |
| allowed_domains | list | [www.scstatehouse.gov, scstatehouse.gov] | Domains to crawl deeply |
| ignore_patterns | list | [*.pdf, *.zip, mailto:*, javascript:*, tel:*] | URL patterns to skip |
| log_level | string | INFO | Logging verbosity |

## Error Classification

| Category | Trigger |
|----------|---------|
| 404_not_found | HTTP 404 response |
| 4xx_client_error | HTTP 400-499 (non-404) |
| 5xx_server_error | HTTP 500-599 |
| timeout | Playwright TimeoutError or "timeout" in message |
| ssl_error | SSL/certificate exceptions |
| connection_refused | ECONNREFUSED |
| dns_failure | DNS resolution failure |
| connection_reset | ECONNRESET |
| network_error | net::ERR_* errors |
| unknown_error | Unclassified exceptions |

## Output

### Per-Run Reports (`reports/`)
- **JSON** (`run_YYYY-MM-DDTHH-MM-SS.json`): Full detail with config, summary stats, broken links array
- **Text** (`run_YYYY-MM-DDTHH-MM-SS_summary.txt`): Human-readable summary with counts and detailed listing

### Persistent History (`logs/`)
- **history.jsonl**: Append-only, one JSON object per line per run
- **Per-run log** (`run_YYYY-MM-DDTHH-MM-SS.log`): Detailed worker activity log

### LinkError Record Fields
- url, referrer, status_code, error_type, error_message
- worker_id, depth, is_external, timestamp

## Graceful Shutdown
- SIGINT/SIGTERM sets asyncio.Event
- Workers finish current navigation then exit
- Reporter generates partial results from collected data

## Dependencies
- Python 3.9+
- playwright 1.58.0
- PyYAML >= 6.0

## Future Enhancements (Recommended)
1. Screenshot capture on error pages
2. Page load performance metrics (TTFB, DOM loaded)
3. Sitemap XML generation from visited URLs
4. Accessibility audit via axe-core injection (Section 508)
5. Diff reports between runs (new broken, fixed, still broken)
6. Retry queue for transient failures (timeouts, resets)
7. Adaptive rate limiting on 429s or consecutive failures
8. Slack/email notifications when broken count exceeds threshold
