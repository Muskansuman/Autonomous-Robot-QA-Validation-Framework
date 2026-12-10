"""Update, deletion and failure-handling behaviour (uses a writable corpus copy)."""
import re
import threading

import pytest

from retrieval_platform.embeddings.encoder import build_encoder
from retrieval_platform.indexing.index_manager import IndexManager, InjectedFault
from retrieval_platform.retrieval.service import RetrievalService


class Faults:
    armed = None

    def __call__(self, stage):
        if self.armed == stage:
            self.armed = None
            raise InjectedFault(stage)


@pytest.fixture()
def env(cfg, corpus_copy):
    faults = Faults()
    im = IndexManager(encoder=build_encoder(cfg["retrieval"]["embedding"], "lsa"), settings=cfg, root=corpus_copy,
                      storage_dir=corpus_copy / "var", fault_hook=faults)
    im.build_from_directory(corpus_copy / "data" / "sample_docs")
    yield im, RetrievalService(im, cfg), faults, corpus_copy / "data" / "sample_docs"
    im.vectors.close()


def bump(text, date, old, new):
    return re.sub(r"^updated_at: .*$", f"updated_at: '{date}'", text, count=1, flags=re.M).replace(old, new)


def kw_texts(svc, q):
    return " ".join(r.text for r in svc.retrieve(q, 10, mode="keyword").results)


def test_update_replaces_old_chunks(env):
    im, svc, _, src = env
    p = src / "qos_guide.md"
    p.write_text(bump(p.read_text(), "2026-09-01", "priority percent 20", "priority percent 35"))
    r = im.ingest_file(p)
    assert r["status"] == "succeeded" and r["action"] == "updated" and r["verification"]["ok"]
    t = kw_texts(svc, "priority percent voice")
    assert "priority percent 35" in t and "priority percent 20" not in t
    assert im.stats()["orphan_chunk_rows"] == 0


def test_unchanged_and_duplicate_events_are_skipped(env):
    im, _, _, src = env
    assert im.ingest_file(src / "qos_guide.md")["status"] == "skipped_unchanged"
    assert im.ingest_file(src / "qos_guide.md")["status"] == "skipped_unchanged"


def test_out_of_order_version_rejected(env):
    im, _, _, src = env
    p = src / "qos_guide.md"
    orig = p.read_text()
    p.write_text(bump(orig, "2026-09-01", "priority percent 20", "priority percent 35"))
    im.ingest_file(p)
    p.write_text(bump(orig, "2026-01-01", "priority percent 20", "priority percent 22"))
    r = im.ingest_file(p)
    assert r["status"] == "rejected" and "stale_version" in r["error"]


@pytest.mark.parametrize("stage", ["embed", "vector_upsert", "chunk_store", "activate"])
def test_failure_rolls_back_and_keeps_previous_version(env, stage):
    im, svc, faults, src = env
    p = src / "high_availability_vrrp.md"
    p.write_text(bump(p.read_text(), "2026-09-01", "every second", "every 250 milliseconds"))
    faults.armed = stage
    r = im.ingest_file(p)
    assert r["status"] == "failed"
    assert "every second" in kw_texts(svc, "master sends advertisements every")
    assert im.vectors.count({"document_id": "nx500-ha"}) == 6
    assert im.stats()["orphan_chunk_rows"] == 0
    assert im.ingest_file(p)["status"] == "succeeded"  # retry after failure


def test_delete_removes_all_representations(env):
    im, svc, _, _ = env
    r = im.delete_document("nx500-optics")
    assert r["status"] == "deleted" and r["verified_not_retrievable"]
    assert im.vectors.count({"document_id": "nx500-optics"}) == 0
    for mode in ("semantic", "keyword", "hybrid"):
        res = svc.retrieve("laser bias current ageing optic", 10, mode=mode)
        assert all(e.document_id != "nx500-optics" for e in res.results)
    assert im.meta.get_document("nx500-optics")["record_json"] is None  # tombstone only


def test_corrupt_file_rejected(env):
    im, _, _, src = env
    bad = src / "broken.pdf"
    bad.write_bytes((src / "ipsec_vpn_guide.pdf").read_bytes()[:500])
    before = im.stats()["active_chunks"]
    assert im.ingest_file(bad)["status"] == "rejected"
    assert im.stats()["active_chunks"] == before


def test_concurrent_reads_during_updates(env):
    im, svc, _, src = env
    p = src / "high_availability_vrrp.md"
    base = p.read_text()
    errors, stop = [], threading.Event()

    def reader():
        while not stop.is_set():
            try:
                svc.retrieve("vrrp master backup advertisements", 10)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
    ts = [threading.Thread(target=reader) for _ in range(3)]
    for t in ts:
        t.start()
    for i in range(6):
        p.write_text(bump(base, f"2026-10-{10 + i}", "", "") + f"\nRevision {i}.\n")
        assert im.ingest_file(p)["status"] == "succeeded"
    stop.set()
    for t in ts:
        t.join()
    assert not errors


def test_persistence_across_restart(cfg, corpus_copy):
    enc = build_encoder(cfg["retrieval"]["embedding"], "lsa")
    im = IndexManager(encoder=enc, settings=cfg, root=corpus_copy, storage_dir=corpus_copy / "var")
    im.build_from_directory(corpus_copy / "data" / "sample_docs")
    n = im.stats()["active_chunks"]
    enc.save(corpus_copy / "var" / "enc.pkl")
    im.vectors.close()
    enc2 = type(enc).load(corpus_copy / "var" / "enc.pkl")
    im2 = IndexManager(encoder=enc2, settings=cfg, root=corpus_copy, storage_dir=corpus_copy / "var")
    assert im2.stats()["active_chunks"] == n == im2.vectors.count()
    assert RetrievalService(im2, cfg).retrieve("NX-ALM-2041", 1).results[0].chunk_id.startswith("nx500-alarms")
    im2.vectors.close()
