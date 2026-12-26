"""Lightweight in-process HTTP metrics (Prometheus text exposition)."""
from __future__ import annotations

import threading
import time
from collections import defaultdict


class Metrics:
    def __init__(self):
        self.started_at = time.time()
        self._lock = threading.Lock()
        self.requests = 0
        self.errors = 0
        self.latency_sum = 0.0
        self.by_status: dict[int, int] = defaultdict(int)
        self.by_method: dict[str, int] = defaultdict(int)
        self.by_path: dict[str, int] = defaultdict(int)

    def observe(self, method: str, path: str, status: int, duration_s: float) -> None:
        bucket = "/" + "/".join([p for p in path.strip("/").split("/")[:2]]) if path.strip("/") else "/"
        with self._lock:
            self.requests += 1
            if status >= 400:
                self.errors += 1
            self.latency_sum += duration_s
            self.by_status[int(status)] += 1
            self.by_method[method.upper()] += 1
            self.by_path[bucket] += 1

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "uptimeSeconds": round(time.time() - self.started_at, 1),
                "requests": self.requests,
                "errors": self.errors,
                "latencySum": round(self.latency_sum, 6),
                "byStatus": dict(self.by_status),
                "byMethod": dict(self.by_method),
                "byPath": dict(self.by_path),
            }

    def prometheus(self, extra: dict | None = None) -> str:
        with self._lock:
            req = self.requests
            err = self.errors
            lat = self.latency_sum
            statuses = dict(self.by_status)
            methods = dict(self.by_method)
            uptime = time.time() - self.started_at
        lines = [
            "# HELP nepse_uptime_seconds Process uptime in seconds.",
            "# TYPE nepse_uptime_seconds gauge",
            f"nepse_uptime_seconds {uptime:.3f}",
            "# HELP nepse_http_requests_total Total HTTP requests.",
            "# TYPE nepse_http_requests_total counter",
            f"nepse_http_requests_total {req}",
            "# HELP nepse_http_errors_total Total HTTP responses with status >= 400.",
            "# TYPE nepse_http_errors_total counter",
            f"nepse_http_errors_total {err}",
            "# HELP nepse_http_request_duration_seconds_sum Total request duration.",
            "# TYPE nepse_http_request_duration_seconds_sum counter",
            f"nepse_http_request_duration_seconds_sum {lat:.6f}",
            "# HELP nepse_http_request_duration_seconds_count Request duration sample count.",
            "# TYPE nepse_http_request_duration_seconds_count counter",
            f"nepse_http_request_duration_seconds_count {req}",
            "# HELP nepse_http_requests_by_status_total Requests by status code.",
            "# TYPE nepse_http_requests_by_status_total counter",
        ]
        for st, n in sorted(statuses.items()):
            lines.append(f'nepse_http_requests_by_status_total{{status="{st}"}} {n}')
        lines.append("# HELP nepse_http_requests_by_method_total Requests by method.")
        lines.append("# TYPE nepse_http_requests_by_method_total counter")
        for m, n in sorted(methods.items()):
            lines.append(f'nepse_http_requests_by_method_total{{method="{m}"}} {n}')
        for k, v in (extra or {}).items():
            try:
                lines.append(f"nepse_{k} {float(v):.0f}")
            except Exception:
                pass
        return "\n".join(lines) + "\n"


_metrics = Metrics()


def get_metrics() -> Metrics:
    return _metrics
