# SC Statehouse Playwright Swarm Crawler

A Python/Playwright-based link checker that launches a configurable swarm of concurrent browser instances to crawl [www.scstatehouse.gov](https://www.scstatehouse.gov), detect broken links, and produce detailed reports with historical run tracking.

## Features

- **Concurrent browser swarm** - Spin up N Playwright browser instances that crawl in parallel
- **Configurable depth** - Navigate up to N pages deep from the homepage (default 10)
- **Headless or headful** - Toggle browser visibility via config
- **Broken link detection** - Catches 404s, 5xx errors, timeouts, SSL failures, DNS issues, and more
- **External link checking** - HEAD-checks outbound links without following them deeper
- **Smart deduplication** - Workers coordinate via shared state so no URL is visited twice
- **Politeness throttling** - Configurable delay between requests to avoid overloading the server
- **Detailed reports** - JSON and human-readable text reports per run
- **Run history** - Persistent JSONL log tracks results across runs over time
- **Graceful shutdown** - Ctrl+C stops workers cleanly and still generates a partial report

## Requirements

- Python 3.9+
- Playwright 1.58.0+
- PyYAML 6.0+

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Install Playwright browsers (if not already installed)
playwright install chromium
```

## Usage

```bash
# Run with default config (5 workers, headless, 10 depth)
python3 main.py

# Run with a custom config file
python3 main.py --config my_config.yaml
```

### Headful Mode (see the browsers)

Edit `config.yaml`:

```yaml
headless: false
browser_instances: 2   # fewer instances recommended for headful
```

### Quick Shallow Scan

```yaml
browser_instances: 3
max_depth: 3
```

### Deep Thorough Scan

```yaml
browser_instances: 8
max_depth: 10
page_delay: 1000   # increase politeness for more workers
```

## Configuration

All settings are in `config.yaml`:

| Setting | Default | Description |
|---------|---------|-------------|
| `base_url` | `https://www.scstatehouse.gov` | Starting URL |
| `browser_instances` | `5` | Number of concurrent browser workers |
| `headless` | `true` | Run without browser GUI |
| `max_depth` | `10` | Maximum pages deep from homepage |
| `navigation_timeout` | `30000` | Page load timeout (ms) |
| `request_timeout` | `15000` | External link check timeout (ms) |
| `page_delay` | `500` | Delay between navigations (ms) |
| `browser_type` | `chromium` | Engine: `chromium`, `firefox`, or `webkit` |
| `user_agent` | `SCStatehouseCrawler/1.0` | Custom user agent string |
| `allowed_domains` | scstatehouse.gov variants | Domains to crawl deeply |
| `ignore_patterns` | pdf, zip, mailto, etc. | URL patterns to skip |
| `log_level` | `INFO` | Logging verbosity: DEBUG, INFO, WARNING, ERROR |

## Output

### Reports (`reports/`)

Each run produces two files:

- **JSON** (`run_2026-03-10T18-30-00.json`) - Machine-readable with full details:
  - Configuration used
  - Summary statistics (pages visited, links checked, broken count)
  - Broken links grouped by error type
  - Every broken link with URL, referrer, status code, error type, worker ID, and depth

- **Text Summary** (`run_2026-03-10T18-30-00_summary.txt`) - Human-readable overview:
  ```
  SC Statehouse Crawler - Run Summary
  ==================================================
  Date:              2026-03-10T18-30-00
  Workers:           5
  Max Depth:         10
  Pages Visited:     247
  Broken Links:      14
    Internal:        5
    External:        9

  Broken Links by Type
  ------------------------------
    404_not_found: 8
    timeout: 3
    ssl_error: 2
    dns_failure: 1
  ```

### Logs (`logs/`)

- **Per-run log** (`run_2026-03-10T18-30-00.log`) - Detailed worker activity with timestamps
- **Run history** (`history.jsonl`) - One JSON line per run, tracks trends over time:
  ```json
  {"timestamp":"2026-03-10T18-30-00","pages_visited":247,"broken_count":14,"broken_by_type":{"404_not_found":8}}
  ```

## Error Categories

| Category | Trigger |
|----------|---------|
| `404_not_found` | HTTP 404 |
| `4xx_client_error` | HTTP 400-499 (non-404) |
| `5xx_server_error` | HTTP 500-599 |
| `timeout` | Page load or request timeout |
| `ssl_error` | SSL/certificate failures |
| `connection_refused` | Server not accepting connections |
| `dns_failure` | Domain name resolution failed |
| `connection_reset` | Connection dropped |
| `network_error` | Other network-level errors |

## How It Works

1. **Seed collection** - The homepage is loaded once to extract all internal links
2. **Distribution** - Seed links are distributed round-robin across N workers so each starts on a different path
3. **Crawling** - Each worker navigates its pages, extracts links, and adds new internal links to its local queue
4. **Deduplication** - A shared coordinator ensures no URL is visited twice across any worker
5. **External checks** - Outbound links get a HEAD request to verify they work, but aren't followed deeper
6. **Reporting** - After all workers finish (or on Ctrl+C), reports are generated from collected data

## Project Structure

```
├── main.py                  # Entry point / orchestrator
├── config.yaml              # Runtime configuration
├── crawler/
│   ├── __init__.py
│   ├── coordinator.py       # Shared state, URL dedup, seed collection
│   ├── errors.py            # Error classification and data classes
│   ├── reporter.py          # Report generation (JSON, text, history)
│   └── worker.py            # Browser worker (async navigation loop)
├── requirements.txt
├── SPEC.md                  # Technical specification
├── logs/                    # Auto-created at runtime
└── reports/                 # Auto-created at runtime
```

## Future Enhancements

Planned features for consideration:

1. **Screenshot on error** - Capture screenshots of broken/error pages for visual debugging
2. **Performance metrics** - Record TTFB and load times per URL to identify slow pages
3. **Sitemap generation** - Emit a sitemap.xml from all discovered URLs
4. **Accessibility audit** - Inject axe-core to check WCAG/Section 508 compliance
5. **Run diff reports** - Compare runs to show new broken links, fixed links, and persistent issues
6. **Retry queue** - Re-check transient failures (timeouts, connection resets) before confirming broken
7. **Adaptive rate limiting** - Auto-throttle on 429s or consecutive failures
8. **Notifications** - Slack/email alerts when broken link count exceeds a threshold
