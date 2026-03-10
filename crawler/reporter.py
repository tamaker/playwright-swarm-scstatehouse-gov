import json
import os
import logging
from collections import Counter

logger = logging.getLogger(__name__)


class Reporter:
    """Generates JSON reports, human-readable summaries, and persistent history."""

    def __init__(self, config, coordinator, timestamp):
        self.config = config
        self.coordinator = coordinator
        self.timestamp = timestamp

    def generate(self):
        """Generate all report outputs."""
        os.makedirs("reports", exist_ok=True)
        os.makedirs("logs", exist_ok=True)

        broken = self.coordinator.broken_links
        stats = self.coordinator.stats
        visited = self.coordinator.visited

        self._write_json_report(broken, stats, visited)
        self._write_text_summary(broken, stats, visited)
        self._append_history(broken, stats, visited)

        logger.info("Reports written to reports/ directory")

    def _write_json_report(self, broken, stats, visited):
        """Write detailed JSON report."""
        # Build config copy without non-serializable items
        safe_config = {k: v for k, v in self.config.items()}

        report = {
            "run_timestamp": self.timestamp,
            "config": safe_config,
            "summary": {
                "total_pages_visited": stats.get("pages_visited", 0),
                "total_links_checked": stats.get("links_checked", 0),
                "total_unique_urls": len(visited),
                "total_broken_links": len(broken),
                "broken_by_type": dict(Counter(e.error_type for e in broken)),
                "internal_broken": len([e for e in broken if not e.is_external]),
                "external_broken": len([e for e in broken if e.is_external]),
            },
            "broken_links": [e.to_dict() for e in broken]
        }

        path = "reports/run_{}.json".format(self.timestamp)
        with open(path, "w") as f:
            json.dump(report, f, indent=2)
        logger.info("JSON report: %s", path)

    def _write_text_summary(self, broken, stats, visited):
        """Write human-readable text summary."""
        path = "reports/run_{}_summary.txt".format(self.timestamp)

        with open(path, "w") as f:
            f.write("SC Statehouse Crawler - Run Summary\n")
            f.write("=" * 50 + "\n")
            f.write("Date:              {}\n".format(self.timestamp))
            f.write("Base URL:          {}\n".format(self.config["base_url"]))
            f.write("Workers:           {}\n".format(self.config["browser_instances"]))
            f.write("Max Depth:         {}\n".format(self.config["max_depth"]))
            f.write("Headless:          {}\n".format(self.config["headless"]))
            f.write("Browser:           {}\n".format(self.config.get("browser_type", "chromium")))
            f.write("-" * 50 + "\n")
            f.write("Pages Visited:     {}\n".format(stats.get("pages_visited", 0)))
            f.write("Links Checked:     {}\n".format(stats.get("links_checked", 0)))
            f.write("Unique URLs:       {}\n".format(len(visited)))
            f.write("Broken Links:      {}\n".format(len(broken)))

            internal_broken = [e for e in broken if not e.is_external]
            external_broken = [e for e in broken if e.is_external]
            f.write("  Internal:        {}\n".format(len(internal_broken)))
            f.write("  External:        {}\n".format(len(external_broken)))
            f.write("\n")

            if broken:
                f.write("Broken Links by Type\n")
                f.write("-" * 30 + "\n")
                for error_type, count in Counter(e.error_type for e in broken).most_common():
                    f.write("  {}: {}\n".format(error_type, count))
                f.write("\n")

                f.write("Detailed Broken Links\n")
                f.write("-" * 30 + "\n")
                for e in sorted(broken, key=lambda x: (x.error_type, x.url)):
                    external_tag = " [EXTERNAL]" if e.is_external else ""
                    f.write("  [{}]{} {}\n".format(e.error_type, external_tag, e.url))
                    f.write("    Referrer: {}\n".format(e.referrer))
                    if e.status_code:
                        f.write("    Status:   {}\n".format(e.status_code))
                    if e.error_message:
                        f.write("    Error:    {}\n".format(e.error_message[:150]))
                    f.write("    Worker:   {}, Depth: {}\n".format(e.worker_id, e.depth))
                    f.write("\n")
            else:
                f.write("No broken links found!\n")

        logger.info("Text summary: %s", path)

    def _append_history(self, broken, stats, visited):
        """Append run summary to persistent history log."""
        path = "logs/history.jsonl"
        entry = {
            "timestamp": self.timestamp,
            "base_url": self.config["base_url"],
            "workers": self.config["browser_instances"],
            "max_depth": self.config["max_depth"],
            "headless": self.config["headless"],
            "pages_visited": stats.get("pages_visited", 0),
            "links_checked": stats.get("links_checked", 0),
            "unique_urls": len(visited),
            "broken_count": len(broken),
            "broken_by_type": dict(Counter(e.error_type for e in broken))
        }
        with open(path, "a") as f:
            f.write(json.dumps(entry) + "\n")
        logger.info("History updated: %s", path)
