import asyncio
import fnmatch
import logging
from urllib.parse import urljoin, urlparse

from crawler.errors import LinkError

logger = logging.getLogger(__name__)


class Coordinator:
    """Manages shared state across all crawler workers."""

    def __init__(self, config):
        self.config = config
        self.base_url = config["base_url"]
        self.allowed_domains = set(config.get("allowed_domains", []))
        self.ignore_patterns = config.get("ignore_patterns", [])

        self._visited = set()
        self._visited_lock = asyncio.Lock()
        self._broken_links = []
        self._broken_lock = asyncio.Lock()
        self._stats = {"pages_visited": 0, "links_checked": 0}
        self._stats_lock = asyncio.Lock()
        self.shutdown_event = None

    async def claim_url(self, url):
        """Atomically check if URL is unvisited and claim it.
        Returns True if the caller should visit this URL."""
        normalized = self._normalize(url)
        if self._should_ignore(normalized):
            return False
        async with self._visited_lock:
            if normalized in self._visited:
                return False
            self._visited.add(normalized)
            return True

    async def record_broken(self, error):
        """Record a broken link error."""
        async with self._broken_lock:
            self._broken_links.append(error)

    async def increment_stat(self, key, amount=1):
        """Increment a stats counter."""
        async with self._stats_lock:
            self._stats[key] = self._stats.get(key, 0) + amount

    def is_internal(self, url):
        """Check if a URL belongs to an allowed domain."""
        parsed = urlparse(url)
        return parsed.hostname in self.allowed_domains

    async def collect_seeds(self, browser):
        """Load the homepage and extract all unique internal links as seeds."""
        logger.info("Collecting seed links from %s", self.base_url)
        ctx = await browser.new_context(
            user_agent=self.config.get("user_agent", "")
        )
        page = await ctx.new_page()

        try:
            await page.goto(
                self.base_url,
                timeout=self.config["navigation_timeout"],
                wait_until="domcontentloaded"
            )
            hrefs = await page.eval_on_selector_all(
                "a[href]",
                "els => els.map(e => e.href)"
            )
        finally:
            await ctx.close()

        seeds = []
        seen = set()
        for href in hrefs:
            full = urljoin(self.base_url, href)
            norm = self._normalize(full)
            if norm and self.is_internal(full) and norm not in seen and not self._should_ignore(norm):
                seen.add(norm)
                seeds.append(full)

        # Mark homepage as visited
        async with self._visited_lock:
            self._visited.add(self._normalize(self.base_url))

        logger.info("Found %d seed links on homepage", len(seeds))
        return seeds

    def _normalize(self, url):
        """Normalize a URL: strip fragments, trailing slashes, lowercase hostname."""
        parsed = urlparse(url)
        if not parsed.hostname:
            return None
        path = parsed.path.rstrip("/") or "/"
        scheme = parsed.scheme or "https"
        return "{}://{}{}".format(scheme, parsed.hostname.lower(), path)

    def _should_ignore(self, url):
        """Check if URL matches any ignore pattern."""
        if not url:
            return True
        parsed = urlparse(url)
        for pattern in self.ignore_patterns:
            if fnmatch.fnmatch(url, pattern) or fnmatch.fnmatch(parsed.path, pattern):
                return True
        return False

    @property
    def visited(self):
        return self._visited

    @property
    def broken_links(self):
        return self._broken_links

    @property
    def stats(self):
        return self._stats
