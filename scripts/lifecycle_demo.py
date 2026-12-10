"""Index lifecycle demonstration with verification of every operational case
listed in the project plan. Runs against a temporary copy of the sample corpus.

Writes artifacts/reports/index_lifecycle_report.json and .md

Usage: python scripts/lifecycle_demo.py
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from retrieval_platform.common.config import settings  # noqa: E402
from retrieval_platform.embeddings.encoder import build_encoder  # noqa: E402
from retrieval_platform.indexing.index_manager import IndexManager, InjectedFault  # noqa: E402
from retrieval_platform.retrieval.service import RetrievalService  # noqa: E402

NEW_DOC = """---
document_id: nx500-lldp
title: LLDP Neighbor Discovery Guide
document_type: configuration_guide
product: nx500
version: "2.0"
published_at: "2026-04-01"
updated_at: "2026-04-01"
---

# LLDP Neighbor Discovery Guide

## Using LLDP

### Viewing Neighbors

Link Layer Discovery Protocol (LLDP) advertises device identity and port details to directly connected neighbours.
Display discovered neighbours with `show lldp neighbors detail`. LLDP is also how the router detects a duplex
mismatch with the remote port. Disable LLDP transmission on untrusted Internet-facing ports with `no lldp transmit`.
"""


def set_updated_at(text: str, date: str) -> str:
    out, n = re.subn(r"^updated_at: .*$", f"updated_at: '{date}'", text, count=1, flags=re.M)
    assert n == 1, "updated_at line not found"
    return out


class Faults:
    def __init__(self):
        self.armed: str | None = None

    def __call__(self, stage: str) -> None:
        if self.armed == stage:
            self.armed = None
            raise InjectedFault(f"injected failure at stage '{stage}'")


def top_ids(svc, q, k=5, filters=None):
    return [r.chunk_id for r in svc.retrieve(q, k, filters, mode="hybrid").results]


def text_hits(svc, needle, q):
    return [r.chunk_id for r in svc.retrieve(q, 10, mode="keyword").results if needle in r.text]


def main() -> int:
    s = settings()
    tmp = Path(tempfile.mkdtemp(prefix="rp-lifecycle-"))
    src = tmp / "data" / "sample_docs"
    shutil.copytree(ROOT / "data" / "sample_docs", src)
    faults = Faults()
    im = IndexManager(encoder=build_encoder(s["retrieval"]["embedding"]), settings=s, root=tmp,
                      storage_dir=tmp / "var", fault_hook=faults)
    t0 = time.perf_counter()
    build = im.build_from_directory(src)
    svc = RetrievalService(im, s)
    cases: list[dict] = []

    def case(name, ok, **details):
        cases.append({"case": name, "passed": bool(ok), **details})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")

    case("initial build", all(r["status"] == "succeeded" for r in build), documents=len(build),
         seconds=round(time.perf_counter() - t0, 2), stats={k: im.stats()[k] for k in
                                                              ("active_documents", "active_chunks", "vector_points")})

    # 1. new document added
    (src / "lldp_guide.md").write_text(NEW_DOC)
    r = im.ingest_file(src / "lldp_guide.md")
    hits = top_ids(svc, "show lldp neighbors detail")
    case("new document added", r["status"] == "succeeded" and r["action"] == "added"
         and hits and hits[0].startswith("nx500-lldp:"), job=r["job_id"], top_hit=hits[:1],
         verification=r["verification"])

    # 2. unchanged document reprocessed / 3. duplicate ingestion event
    r = im.ingest_file(src / "qos_guide.md")
    case("unchanged document reprocessed is skipped", r["status"] == "skipped_unchanged", job=r["job_id"])
    r1 = im.ingest_file(src / "lldp_guide.md")
    r2 = im.ingest_file(src / "lldp_guide.md")
    case("duplicate ingestion event is idempotent", r1["status"] == r2["status"] == "skipped_unchanged"
         and im.vectors.count({"document_id": "nx500-lldp"}) == 1)

    # 4. existing document changed
    qos = src / "qos_guide.md"
    original_qos = qos.read_text()
    before_chunks = im.vectors.count({"document_id": "nx500-qos"})
    changed = set_updated_at(original_qos.replace("priority percent 20", "priority percent 33"), "2026-05-01")
    changed += "\n## Hierarchical QoS\n\n### Parent Shaper with Child Policy\n\nApply a parent shaper at the " \
               "contracted WAN rate and nest the WAN-OUT policy as a child so that prioritisation happens inside " \
               "the shaped rate. Use `service-policy WAN-OUT` under the parent class-default.\n"
    qos.write_text(changed)
    r = im.ingest_file(qos)
    old_visible = text_hits(svc, "priority percent 20", "priority percent voice policy map")
    new_visible = text_hits(svc, "priority percent 33", "priority percent voice policy map")
    hqos = top_ids(svc, "parent shaper child policy hierarchical qos")
    stats = im.stats()
    case("existing document changed (controlled replacement)",
         r["status"] == "succeeded" and r["action"] == "updated" and not old_visible and new_visible
         and hqos[0].startswith("nx500-qos:hierarchical-qos") and stats["orphan_chunk_rows"] == 0,
         chunks_before=before_chunks, chunks_after=r["chunks"], stale_text_retrievable=bool(old_visible),
         new_text_retrievable=bool(new_visible), orphan_chunk_rows=stats["orphan_chunk_rows"],
         vector_points_for_doc=im.vectors.count({"document_id": "nx500-qos"}))

    # 5. older version arrives after newer
    qos.write_text(original_qos.replace("priority percent 20", "priority percent 25"))
    r = im.ingest_file(qos)
    case("older version arriving after newer is rejected", r["status"] == "rejected"
         and "stale_version" in r["error"] and text_hits(svc, "priority percent 33", "priority percent voice"),
         error=r.get("error"))
    qos.write_text(changed)

    # 6. parsing fails partway (corrupt / truncated PDF)
    pdf = src / "optics_transceivers.pdf"
    corrupt = src / "corrupt_upload.pdf"
    corrupt.write_bytes(pdf.read_bytes()[: len(pdf.read_bytes()) // 3])
    n_before = im.stats()["active_chunks"]
    r = im.ingest_file(corrupt)
    case("corrupt/truncated source is rejected without index changes",
         r["status"] == "rejected" and im.stats()["active_chunks"] == n_before, error=r.get("error"))
    corrupt.unlink()

    # empty file
    empty = src / "empty.md"
    empty.write_text("---\ndocument_id: empty-doc\ntitle: Empty\nproduct: nx500\nversion: '1'\n---\n\n# Empty\n")
    r = im.ingest_file(empty)
    case("empty / near-empty document is rejected", r["status"] == "rejected", error=r.get("error"))
    empty.unlink()

    # unsupported format
    bad = src / "notes.docx"
    bad.write_bytes(b"PK\x03\x04 not really a docx")
    r = im.ingest_file(bad)
    case("unsupported file type is rejected", r["status"] == "rejected", error=r.get("error"))
    bad.unlink()

    # duplicate content under a different id
    dup = src / "dup.md"
    dup.write_text(changed.replace("document_id: nx500-qos", "document_id: nx500-qos-copy"))
    r = im.ingest_file(dup)
    case("duplicate content under a different document_id is rejected", r["status"] == "rejected"
         and "duplicate_content" in r["error"], error=r.get("error"))
    dup.unlink()

    # 7. embedding service fails  /  8. index write fails  /  9. retry after partial failure
    ha = src / "high_availability_vrrp.md"
    ha_orig = ha.read_text()
    ha.write_text(set_updated_at(ha_orig.replace("every second", "every 100 milliseconds"), "2026-05-02"))
    for stage, label in (("embed", "embedding service fails"), ("chunk_store", "index write fails after vector upsert"),
                         ("activate", "failure just before activation")):
        faults.armed = stage
        r = im.ingest_file(ha)
        old_still = text_hits(svc, "every second", "vrrp master advertisements every second")
        points = im.vectors.count({"document_id": "nx500-ha"})
        case(f"{label}: rolled back, previous version still served",
             r["status"] == "failed" and old_still and points == 6 and im.stats()["orphan_chunk_rows"] == 0,
             error=r.get("error"), previous_version_retrievable=bool(old_still), vector_points_for_doc=points)
    r = im.ingest_file(ha)
    case("retry after partial failure succeeds", r["status"] == "succeeded"
         and text_hits(svc, "every 100 milliseconds", "vrrp master advertisements every"), job=r["job_id"])

    # GC failure leaves invisible orphans that are cleaned later
    ha.write_text(set_updated_at(ha.read_text(), "2026-05-03").replace("three intervals",
                                                                       "three advertisement intervals"))
    faults.armed = "gc"
    r = im.ingest_file(ha)
    orphans = im.stats()["orphan_chunk_rows"]
    leaked = text_hits(svc, "every 100 milliseconds, if", "backups stop receiving them for three intervals")
    gc = im.gc_orphans()
    case("garbage-collection failure: orphans invisible, cleaned by gc_orphans",
         r["status"] == "succeeded" and orphans > 0 and not leaked and im.stats()["orphan_chunk_rows"] == 0,
         orphans_after_failure=orphans, gc=gc)

    # 10. document removed
    probe = "show lldp neighbors detail"
    r = im.delete_document("nx500-lldp")
    after = [c for c in top_ids(svc, probe, 10) if c.startswith("nx500-lldp")]
    tomb = im.meta.get_document("nx500-lldp")
    case("document removed and verified non-retrievable", r["status"] == "deleted" and not after
         and im.vectors.count({"document_id": "nx500-lldp"}) == 0 and tomb["record_json"] is None,
         verification=r, tombstone_fields_retained=[k for k, v in tomb.items() if v is not None])
    r = im.delete_document("nx500-lldp")
    case("deleting an already-deleted document is a no-op", r["status"] == "not_found")

    # concurrent retrieval and index update
    errors, mixed, n_queries = [], [], [0]
    stop = threading.Event()

    def reader():
        while not stop.is_set():
            try:
                res = svc.retrieve("vrrp advertisements master backup", 10, mode="hybrid")
                hashes = {im.get_chunk(r.chunk_id).document_hash for r in res.results
                          if r.document_id == "nx500-ha" and im.get_chunk(r.chunk_id)}
                if len(hashes) > 1:
                    mixed.append(hashes)
                n_queries[0] += 1
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))
    threads = [threading.Thread(target=reader) for _ in range(3)]
    for t in threads:
        t.start()
    base = ha.read_text()
    for i in range(8):
        ha.write_text(set_updated_at(base, f"2026-06-{10 + i:02d}") + f"\nRevision note {i}.\n")
        im.ingest_file(ha)
    stop.set()
    for t in threads:
        t.join()
    case("concurrent retrieval during 8 updates: no errors, no mixed versions",
         not errors and not mixed, reader_queries=n_queries[0], errors=errors[:3], mixed_version_results=len(mixed))

    final = im.stats()
    report = {"run_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "cases": cases,
              "passed": sum(c["passed"] for c in cases), "total": len(cases), "final_index_stats": final,
              "recent_events": im.meta.events(12)}
    out = ROOT / "artifacts" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index_lifecycle_report.json").write_text(json.dumps(report, indent=2, default=str))
    md = ["# Index Lifecycle Verification Report", "",
          f"Run at {report['run_at']} against a temporary copy of the sample corpus. "
          f"**{report['passed']}/{report['total']} cases passed.**", "",
          "| # | Case | Result |", "|---|------|--------|"]
    md += [f"| {i} | {c['case']} | {'PASS' if c['passed'] else 'FAIL'} |" for i, c in enumerate(cases, 1)]
    md += ["", "Final index state:", "", "```json", json.dumps({k: final[k] for k in (
        "active_documents", "deleted_documents", "active_chunks", "orphan_chunk_rows", "vector_points",
        "keyword_index_size", "jobs", "vector_keyword_consistent")}, indent=2), "```", "",
           "Full per-case details (job ids, errors, counts): `index_lifecycle_report.json`."]
    (out / "index_lifecycle_report.md").write_text("\n".join(md) + "\n")
    im.vectors.close()
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"{report['passed']}/{report['total']} passed")
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
