from dataclasses import dataclass, field, asdict
from datetime import datetime


@dataclass
class LinkError:
    """Represents a broken or problematic link discovered during crawling."""
    url: str
    referrer: str
    status_code: int
    error_type: str
    error_message: str = ""
    worker_id: int = 0
    depth: int = 0
    is_external: bool = False
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self):
        return asdict(self)


def classify_error(status_code=None, exception=None):
    """Classify an error into a category based on status code or exception."""
    if status_code:
        if status_code == 404:
            return "404_not_found"
        elif 400 <= status_code < 500:
            return "4xx_client_error"
        elif 500 <= status_code < 600:
            return "5xx_server_error"

    if exception:
        msg = str(exception).lower()
        if "timeout" in msg or "Timeout" in type(exception).__name__:
            return "timeout"
        elif "ssl" in msg or "certificate" in msg:
            return "ssl_error"
        elif "econnrefused" in msg or "connection refused" in msg:
            return "connection_refused"
        elif "dns" in msg or "getaddrinfo" in msg or "name or service not known" in msg:
            return "dns_failure"
        elif "econnreset" in msg or "connection reset" in msg:
            return "connection_reset"
        elif "net::err" in msg:
            return "network_error"

    return "unknown_error"
