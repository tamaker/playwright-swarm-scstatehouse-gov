import argparse
import asyncio
import logging
import os
import signal
import sys
from datetime import datetime

import yaml
from playwright.async_api import async_playwright

from crawler.coordinator import Coordinator
from crawler.worker import Worker
from crawler.reporter import Reporter


def setup_logging(config, timestamp):
    """Configure dual logging to file and console."""
    os.makedirs("logs", exist_ok=True)
    log_level = getattr(logging, config.get("log_level", "INFO").upper(), logging.INFO)

    log_format = "%(asctime)s [%(name)s] %(levelname)s: %(message)s"
    log_file = "logs/run_{}.log".format(timestamp)

    # Root logger
    root = logging.getLogger()
    root.setLevel(log_level)

    # File handler
    fh = logging.FileHandler(log_file)
    fh.setLevel(log_level)
    fh.setFormatter(logging.Formatter(log_format))
    root.addHandler(fh)

    # Console handler
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(log_level)
    ch.setFormatter(logging.Formatter(log_format))
    root.addHandler(ch)

    return log_file


def load_config(config_path):
    """Load YAML configuration file."""
    with open(config_path) as f:
        config = yaml.safe_load(f)
    return config


async def run_crawler(config, timestamp):
    """Main crawler coroutine."""
    logger = logging.getLogger("main")
    coordinator = Coordinator(config)

    # Setup shutdown event
    shutdown_event = asyncio.Event()
    coordinator.shutdown_event = shutdown_event

    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, shutdown_event.set)

    browser_type_name = config.get("browser_type", "chromium")
    headless = config.get("headless", True)
    num_workers = config.get("browser_instances", 5)

    logger.info("=" * 60)
    logger.info("SC Statehouse Playwright Swarm Crawler")
    logger.info("=" * 60)
    logger.info("Base URL:    %s", config["base_url"])
    logger.info("Workers:     %d", num_workers)
    logger.info("Max Depth:   %d", config["max_depth"])
    logger.info("Headless:    %s", headless)
    logger.info("Browser:     %s", browser_type_name)
    logger.info("=" * 60)

    async with async_playwright() as pw:
        # Select browser type
        if browser_type_name == "firefox":
            browser_type = pw.firefox
        elif browser_type_name == "webkit":
            browser_type = pw.webkit
        else:
            browser_type = pw.chromium

        browser = await browser_type.launch(headless=headless)
        logger.info("Browser launched (%s, headless=%s)", browser_type_name, headless)

        # Phase 1: Collect seed links from homepage
        try:
            seed_links = await coordinator.collect_seeds(browser)
        except Exception as exc:
            logger.error("Failed to collect seeds from homepage: %s", exc)
            await browser.close()
            return

        if not seed_links:
            logger.warning("No seed links found on homepage. Exiting.")
            await browser.close()
            return

        # Phase 2: Distribute seeds round-robin among workers
        worker_seeds = [[] for _ in range(num_workers)]
        for i, link in enumerate(seed_links):
            worker_seeds[i % num_workers].append(link)

        logger.info("Distributed %d seeds across %d workers", len(seed_links), num_workers)

        # Phase 3: Launch workers concurrently
        tasks = []
        for i in range(num_workers):
            ctx = await browser.new_context(
                user_agent=config.get("user_agent", "")
            )
            worker = Worker(i, ctx, coordinator, config)
            tasks.append(worker.run(worker_seeds[i]))

        logger.info("All workers launched. Crawling...")

        # Wait for all workers to complete
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Log any worker exceptions
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error("Worker %d failed with exception: %s", i, result)

        await browser.close()
        logger.info("Browser closed")

    # Phase 4: Generate reports
    reporter = Reporter(config, coordinator, timestamp)
    reporter.generate()

    # Print final summary to console
    stats = coordinator.stats
    broken = coordinator.broken_links
    logger.info("=" * 60)
    logger.info("CRAWL COMPLETE")
    logger.info("Pages visited: %d", stats.get("pages_visited", 0))
    logger.info("Links checked: %d", stats.get("links_checked", 0))
    logger.info("Unique URLs:   %d", len(coordinator.visited))
    logger.info("Broken links:  %d", len(broken))
    logger.info("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="SC Statehouse Playwright Swarm Crawler"
    )
    parser.add_argument(
        "--config", "-c",
        default="config.yaml",
        help="Path to YAML config file (default: config.yaml)"
    )
    args = parser.parse_args()

    # Load config
    config = load_config(args.config)

    # Generate timestamp for this run
    timestamp = datetime.now().strftime("%Y-%m-%dT%H-%M-%S")

    # Setup logging
    log_file = setup_logging(config, timestamp)

    print("Starting crawler... (log: {})".format(log_file))

    # Run the async crawler
    asyncio.run(run_crawler(config, timestamp))


if __name__ == "__main__":
    main()
