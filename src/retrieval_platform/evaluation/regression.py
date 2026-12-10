"""Retrieval regression check against an approved baseline."""
from __future__ import annotations

import json
from pathlib import Path


def compare(current: dict, baseline: dict, max_drop: dict[str, float]) -> dict:
    """`current`/`baseline` are {config: {metric: value}} for the same split."""
    failures, rows = [], []
    for config, base_metrics in baseline.items():
        cur = current.get(config)
        if cur is None:
            failures.append(f"{config}: missing from current run")
            continue
        for metric, allowed in max_drop.items():
            if metric not in base_metrics:
                continue
            delta = round(cur[metric] - base_metrics[metric], 4)
            status = "fail" if delta < -allowed else "ok"
            rows.append({"config": config, "metric": metric, "baseline": base_metrics[metric],
                         "current": cur[metric], "delta": delta, "allowed_drop": allowed, "status": status})
            if status == "fail":
                failures.append(f"{config} {metric}: {base_metrics[metric]:.4f} -> {cur[metric]:.4f} ({delta:+.4f})")
    return {"passed": not failures, "failures": failures, "comparisons": rows}


def per_query_diff(current_rows: list[dict], baseline_rows: list[dict], metric: str) -> list[dict]:
    base = {r["query_id"]: r["metrics"][metric] for r in baseline_rows}
    out = []
    for r in current_rows:
        if r["query_id"] in base and r["metrics"][metric] != base[r["query_id"]]:
            out.append({"query_id": r["query_id"], "query": r["query"], "baseline": base[r["query_id"]],
                        "current": r["metrics"][metric], "delta": round(r["metrics"][metric] - base[r["query_id"]], 4)})
    return sorted(out, key=lambda x: x["delta"])


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text())
