import asyncio
import logging
from urllib.parse import urljoin, urlparse

from crawler.errors import LinkError, classify_error

logger = logging.getLogger(__name__)


class Worker:
    """A single browser worker that navigates pages and checks links."""

    def __init__(self, worker_id, context, coordinator, config):
        self.id = worker_id
        self.ctx = context
        self.coordinator = coordinator
        self.config = config
        self.max_depth = config["max_depth"]
        self.name = "worker-{}".format(worker_id)
        self.log = logging.getLogger(self.name)

    async def run(self, seed_urls):
        """Run the worker with the given seed URLs."""
        page = await self.ctx.new_page()

        # Queue items: (url, depth, referrer_url)
        queue = [(url, 1, self.config["base_url"]) for url in seed_urls]

        self.log.info("Starting with %d seed URLs", len(seed_urls))

        while queue:
            # Check for shutdown
            if self.coordinator.shutdown_event and self.coordinator.shutdown_event.is_set():
                self.log.info("Shutdown signal received, stopping")
                break

            url, depth, referrer = queue.pop(0)

            if depth > self.max_depth:
                continue

            # Try to claim this URL (atomic dedup)
            claimed = await self.coordinator.claim_url(url)
            if not claimed:
                continue

            self.log.info("[depth=%d] %s", depth, url)

            try:
                response = await page.goto(
                    url,
                    timeout=self.config["navigation_timeout"],
                    wait_until="domcontentloaded"
                )
                await self.coordinator.increment_stat("pages_visited")

                status = response.status if response else 0

                if status >= 400:
                    self.log.warning("[%d] %s (from %s)", status, url, referrer)
                    await self.coordinator.record_broken(LinkError(
                        url=url,
                        referrer=referrer,
                        status_code=status,
                        error_type=classify_error(status_code=status),
                        worker_id=self.id,
                        depth=depth
                    ))
                    continue

                # Extract links from the page
                hrefs = await page.eval_on_selector_all(
                    "a[href]",
                    "els => els.map(e => e.href)"
                )

                for href in hrefs:
                    full_url = urljoin(url, href)
                    await self.coordinator.increment_stat("links_checked")

                    if self.coordinator.is_internal(full_url):
                        # Add internal links to local queue for deeper crawling
                        queue.append((full_url, depth + 1, url))
                    else:
                        # HEAD-check external links without following them
                        await self._check_external(page, full_url, url, depth)

            except Exception as exc:
                error_type = classify_error(exception=exc)
                self.log.warning("[%s] %s - %s", error_type, url, str(exc)[:120])
                await self.coordinator.record_broken(LinkError(
                    url=url,
                    referrer=referrer,
                    status_code=0,
                    error_type=error_type,
                    error_message=str(exc)[:500],
                    worker_id=self.id,
                    depth=depth
                ))

            # Politeness delay
            delay = self.config.get("page_delay", 500) / 1000
            await asyncio.sleep(delay)

        self.log.info("Finished. Queue exhausted or shutdown.")
        await self.ctx.close()

    async def _check_external(self, page, url, referrer, depth):
        """HEAD-check an external URL for broken link detection."""
        try:
            resp = await page.request.head(
                url,
                timeout=self.config.get("request_timeout", 15000)
            )
            if resp.status >= 400:
                self.log.warning("[external %d] %s (from %s)", resp.status, url, referrer)
                await self.coordinator.record_broken(LinkError(
                    url=url,
                    referrer=referrer,
                    status_code=resp.status,
                    error_type=classify_error(status_code=resp.status),
                    worker_id=self.id,
                    depth=depth,
                    is_external=True
                ))
        except Exception as exc:
            error_type = classify_error(exception=exc)
            self.log.debug("[external %s] %s - %s", error_type, url, str(exc)[:80])
            await self.coordinator.record_broken(LinkError(
                url=url,
                referrer=referrer,
                status_code=0,
                error_type=error_type,
                error_message=str(exc)[:500],
                worker_id=self.id,
                depth=depth,
                is_external=True
            ))
