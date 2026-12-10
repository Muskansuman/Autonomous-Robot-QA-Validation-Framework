"""Minimal in-process metrics registry with Prometheus text exposition.

Kept dependency-free; swap for prometheus_client or OpenTelemetry in production.
"""
from __future__ import annotations

import threading
from collections import defaultdict


class Metrics:
    def __init__(self, buckets_ms: list[float]):
        self.buckets = sorted(buckets_ms)
        self._lock = threading.Lock()
        self.counters: dict[tuple, float] = defaultdict(float)
        self.hist: dict[tuple, list[int]] = {}
        self.hist_sum: dict[tuple, float] = defaultdict(float)
        self.hist_count: dict[tuple, int] = defaultdict(int)

    def inc(self, name: str, value: float = 1.0, **labels) -> None:
        with self._lock:
            self.counters[(name, tuple(sorted(labels.items())))] += value

    def observe_ms(self, name: str, value: float, **labels) -> None:
        key = (name, tuple(sorted(labels.items())))
        with self._lock:
            b = self.hist.setdefault(key, [0] * (len(self.buckets) + 1))
            for i, edge in enumerate(self.buckets):
                if value <= edge:
                    b[i] += 1
            b[-1] += 1
            self.hist_sum[key] += value
            self.hist_count[key] += 1

    def snapshot(self) -> dict:
        with self._lock:
            out = {"counters": {f"{n}{dict(l) if l else ''}": v for (n, l), v in self.counters.items()},
                   "latency_ms": {}}
            for (n, l), b in self.hist.items():
                cnt = self.hist_count[(n, l)]
                p50 = self._quantile(b, cnt, 0.5)
                p95 = self._quantile(b, cnt, 0.95)
                out["latency_ms"][f"{n}{dict(l) if l else ''}"] = {
                    "count": cnt, "mean": round(self.hist_sum[(n, l)] / cnt, 3) if cnt else 0,
                    "p50_bucket_le": p50, "p95_bucket_le": p95}
            return out

    def _quantile(self, b: list[int], cnt: int, q: float):
        target = q * cnt
        for i, edge in enumerate(self.buckets):
            if b[i] >= target:
                return edge
        return "+Inf"

    def prometheus(self) -> str:
        lines = []
        with self._lock:
            for (n, l), v in sorted(self.counters.items()):
                lab = ",".join(f'{k}="{val}"' for k, val in l)
                lines.append(f"{n}{{{lab}}} {v}")
            for (n, l), b in sorted(self.hist.items()):
                base = ",".join(f'{k}="{val}"' for k, val in l)
                for i, edge in enumerate(self.buckets):
                    lab = ",".join(x for x in (base, f'le="{edge}"') if x)
                    lines.append(f"{n}_bucket{{{lab}}} {b[i]}")
                lab = ",".join(x for x in (base, 'le="+Inf"') if x)
                lines.append(f"{n}_bucket{{{lab}}} {b[-1]}")
                lines.append(f"{n}_sum{{{base}}} {self.hist_sum[(n, l)]}")
                lines.append(f"{n}_count{{{base}}} {self.hist_count[(n, l)]}")
        return "\n".join(lines) + "\n"
