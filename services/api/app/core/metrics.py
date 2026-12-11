"""Lightweight in-process Prometheus-format metrics (no PII labels)."""
import threading
from collections import defaultdict

BUCKETS = (0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)


class Metrics:
    def __init__(self):
        self._lock = threading.Lock()
        self.requests: dict[tuple, int] = defaultdict(int)
        self.hist: dict[tuple, list[int]] = defaultdict(lambda: [0] * (len(BUCKETS) + 1))
        self.sums: dict[tuple, float] = defaultdict(float)
        self.counters: dict[str, int] = defaultdict(int)

    def observe(self, method: str, route: str, status: int, seconds: float) -> None:
        key = (method, route)
        with self._lock:
            self.requests[(method, route, status // 100)] += 1
            idx = next((i for i, b in enumerate(BUCKETS) if seconds <= b), len(BUCKETS))
            self.hist[key][idx] += 1
            self.sums[key] += seconds

    def inc(self, name: str, n: int = 1) -> None:
        with self._lock:
            self.counters[name] += n

    def render(self, job_depth: dict | None = None) -> str:
        lines = ["# TYPE vb_http_requests_total counter"]
        with self._lock:
            for (m, r, s), n in sorted(self.requests.items()):
                lines.append(f'vb_http_requests_total{{method="{m}",route="{r}",class="{s}xx"}} {n}')
            lines.append("# TYPE vb_http_request_seconds histogram")
            for (m, r), counts in sorted(self.hist.items()):
                cum = 0
                for b, c in zip(BUCKETS + (float("inf"),), counts, strict=True):
                    cum += c
                    le = "+Inf" if b == float("inf") else b
                    lines.append(f'vb_http_request_seconds_bucket{{method="{m}",route="{r}",le="{le}"}} {cum}')
                lines.append(f'vb_http_request_seconds_sum{{method="{m}",route="{r}"}} {self.sums[(m, r)]:.6f}')
                lines.append(f'vb_http_request_seconds_count{{method="{m}",route="{r}"}} {cum}')
            for name, n in sorted(self.counters.items()):
                lines.append(f"vb_{name}_total {n}")
        for status, n in sorted((job_depth or {}).items()):
            lines.append(f'vb_jobs{{status="{status}"}} {n}')
        return "\n".join(lines) + "\n"


METRICS = Metrics()
