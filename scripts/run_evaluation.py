"""Run the full retrieval evaluation and write artifacts.

Protocol
  1. Semantic encoder selection on the DEV split only (GloVe-SIF vs LSA).
  2. Build the index (selected encoder, structure-aware chunker).
  3. Train the reranker on DEV-split candidates only.
  4. Run the six required configurations on all queries; report the held-out
     TEST split as the headline, DEV and ALL for reference.
  5. Supplementary experiments: chunking strategy, RRF k sensitivity, keyword+rewrite,
     alternative encoder.
  6. Paired bootstrap 95% CIs on TEST; slices; regression check vs baseline.

Usage: python scripts/run_evaluation.py [--save-baseline] [--quick]
"""
from __future__ import annotations

import argparse
import json
import platform as py_platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from retrieval_platform.common.config import PROJECT_ROOT, config_fingerprint, settings  # noqa: E402
from retrieval_platform.evaluation import regression  # noqa: E402
from retrieval_platform.evaluation.dataset import dataset_fingerprint, load_golden  # noqa: E402
from retrieval_platform.evaluation.runner import (CONFIGS, build_platform, paired_bootstrap, run_config,  # noqa: E402
                                                  slices, summarize, train_reranker)

KEY = ("recall@5", "precision@5", "mrr@10", "ndcg@5")


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--save-baseline", action="store_true")
    ap.add_argument("--quick", action="store_true", help="skip supplementary experiments")
    args = ap.parse_args()

    s = settings()
    ev = s["evaluation"]
    ds_path = PROJECT_ROOT / ev["dataset"]
    queries = load_golden(ds_path)
    dev = [q for q in queries if q.split == "dev"]
    k_values = ev["k_values"]
    out_dir = PROJECT_ROOT / "artifacts" / "evaluation"
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {"path": ev["dataset"], "version": ev["dataset_version"], "sha256_12": dataset_fingerprint(ds_path),
                    "n_queries": len(queries), "n_dev": len(dev), "n_test": len(queries) - len(dev)},
        "environment": {"python": sys.version.split()[0], "platform": py_platform.platform(),
                        "cpu_count": __import__("os").cpu_count()},
        "config_fingerprint": config_fingerprint({k: s[k] for k in ("chunking", "retrieval", "evaluation")}),
    }

    # 1. encoder selection on DEV only
    log("encoder selection on dev split")
    enc_sel = {}
    platforms = {}
    for enc in ("glove_sif", "lsa"):
        p = build_platform(s, PROJECT_ROOT, enc)
        platforms[enc] = p
        rows = run_config(p, dev, CONFIGS["semantic"], k_values)
        enc_sel[enc] = {"encoder_id": p.im.encoder.model_id, **{k: summarize(rows)[k] for k in KEY}}
    chosen = max(enc_sel, key=lambda e: enc_sel[e]["ndcg@5"])
    report["encoder_selection_dev"] = {"candidates": enc_sel, "chosen": chosen, "criterion": "dev ndcg@5"}
    log(f"chosen encoder: {chosen} {enc_sel}")

    p = platforms[chosen]
    report["index"] = p.im.stats()

    # 3. reranker trained on DEV
    log("training reranker on dev split")
    rr = train_reranker(p, queries, meta={"encoder": p.im.encoder.model_id, "chunker": p.im.chunker.version})
    rr_path = PROJECT_ROOT / s["retrieval"]["reranker"]["model_path"]
    rr.save(rr_path)
    p.svc.reranker = rr
    from retrieval_platform.retrieval.reranker import FEATURES
    report["reranker"] = {"type": "logistic-regression feature reranker", "path": str(rr_path.relative_to(PROJECT_ROOT)),
                          "meta": rr.meta, "weights": dict(zip(FEATURES, [round(float(w), 3) for w in rr.coef]))}

    # 4. required configurations
    all_rows: dict[str, list[dict]] = {}
    report["configs"] = {}
    for name, cfg in CONFIGS.items():
        log(f"running {name}")
        rows = run_config(p, queries, cfg, k_values)
        all_rows[name] = rows
        report["configs"][name] = {"settings": cfg, "test": summarize(rows, "test"), "dev": summarize(rows, "dev"),
                                   "all": summarize(rows),
                                   "test_direct": summarize(rows, "test", "direct"),
                                   "test_paraphrase": summarize(rows, "test", "paraphrase")}
        with (out_dir / f"per_query_{name.replace('+', '_')}.jsonl").open("w") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")

    # 6. bootstrap + slices
    log("bootstrap CIs and slices")
    comps = [("semantic", "hybrid_rrf"), ("keyword_bm25", "hybrid_rrf"), ("hybrid_rrf", "hybrid+rewrite"),
             ("hybrid_rrf", "hybrid+rerank"), ("hybrid_rrf", "hybrid+rewrite+rerank"),
             ("keyword_bm25", "hybrid+rerank")]
    report["bootstrap_test"] = {f"{b} vs {a}": {m: paired_bootstrap(all_rows[a], all_rows[b], m, "test")
                                                for m in ("ndcg@5", "recall@5", "mrr@10")} for a, b in comps}
    report["slices_test"] = {n: slices(all_rows[n], "test", ("recall@5", "mrr@10", "ndcg@5"))
                             for n in ("semantic", "keyword_bm25", "hybrid_rrf", "hybrid+rerank",
                                       "hybrid+rewrite+rerank")}
    report["slices_all"] = {n: slices([{**r, "split": "x"} for r in all_rows[n]], "x", ("recall@5", "mrr@10", "ndcg@5"))
                            for n in ("semantic", "keyword_bm25", "hybrid_rrf", "hybrid+rerank")}

    # 5. supplementary experiments
    if not args.quick:
        sup: dict = {}
        log("supplementary: alternative encoder, keyword+rewrite")
        other = "lsa" if chosen == "glove_sif" else "glove_sif"
        po = platforms[other]
        rows = run_config(po, queries, CONFIGS["semantic"], k_values)
        sup[f"semantic[{other}]"] = {"test": summarize(rows, "test"), "dev": summarize(rows, "dev"),
                                     "test_paraphrase": summarize(rows, "test", "paraphrase")}
        rows = run_config(po, queries, CONFIGS["hybrid_rrf"], k_values)
        sup[f"hybrid_rrf[{other}]"] = {"test": summarize(rows, "test"), "dev": summarize(rows, "dev"),
                                       "test_paraphrase": summarize(rows, "test", "paraphrase")}
        rows = run_config(p, queries, dict(mode="keyword", use_query_rewriting=True, use_reranking=False), k_values)
        sup["keyword_bm25+rewrite"] = {"test": summarize(rows, "test"), "dev": summarize(rows, "dev"),
                                       "test_paraphrase": summarize(rows, "test", "paraphrase")}

        log("supplementary: chunking strategies")
        chunking = {}
        for label, strat, over in [("structure (max 1200 chars, heading context)", "structure", None),
                                   ("structure without heading context", "structure", {"include_heading_context": False}),
                                   ("fixed 500 chars / 100 overlap", "fixed", {"size_chars": 500, "overlap_chars": 100}),
                                   ("fixed 800 chars / 200 overlap", "fixed", {"size_chars": 800, "overlap_chars": 200})]:
            pc = p if over is None else build_platform(s, PROJECT_ROOT, chosen, strat, over)
            st = pc.im.stats()
            entry = {"chunks": st["active_chunks"],
                     "mean_chunk_chars": round(sum(len(c.text) for c in pc.im.active_chunks()) / st["active_chunks"], 1)}
            for cname in ("semantic", "keyword_bm25", "hybrid_rrf"):
                rows = run_config(pc, queries, CONFIGS[cname], k_values, warmup=False)
                entry[cname] = {"test": {k: summarize(rows, "test")[k] for k in KEY},
                                "all": {k: summarize(rows)[k] for k in KEY},
                                "all_paraphrase": {k: summarize(rows, None, "paraphrase")[k] for k in KEY}}
            chunking[label] = entry
        sup["chunking"] = chunking

        log("supplementary: RRF k sensitivity")
        rrf_k = {}
        original = p.svc.cfg["fusion"]["rrf_k"]
        for k in (1, 10, 30, 60, 100, 300):
            p.svc.cfg["fusion"]["rrf_k"] = k
            rows = run_config(p, queries, CONFIGS["hybrid_rrf"], k_values, warmup=False)
            rrf_k[str(k)] = {"dev": {m: summarize(rows, "dev")[m] for m in KEY},
                             "test": {m: summarize(rows, "test")[m] for m in KEY}}
        p.svc.cfg["fusion"]["rrf_k"] = original
        sup["rrf_k_sensitivity"] = rrf_k
        report["supplementary"] = sup

    # regression vs baseline
    test_metrics = {n: {m: report["configs"][n]["test"][m] for m in ("recall@5", "mrr@10", "ndcg@5")}
                    for n in CONFIGS}
    baseline_path = PROJECT_ROOT / ev["regression"]["baseline"]
    max_drop = {k.replace("mrr", "mrr@10") if k == "mrr" else k: v for k, v in ev["regression"]["max_drop"].items()}
    if args.save_baseline or not baseline_path.exists():
        baseline_path.write_text(json.dumps({"saved_at": report["run_at"], "dataset_sha256_12":
                                             report["dataset"]["sha256_12"], "split": "test",
                                             "metrics": test_metrics}, indent=2))
        report["regression"] = {"status": "baseline_saved", "path": str(baseline_path.relative_to(PROJECT_ROOT))}
    else:
        base = regression.load(baseline_path)
        report["regression"] = regression.compare(test_metrics, base["metrics"], max_drop)
    (out_dir / "latest_metrics.json").write_text(json.dumps(report, indent=2))
    log(f"wrote {out_dir / 'latest_metrics.json'}")

    # console summary
    print(f"\nHeld-out TEST split (n={report['dataset']['n_test']}), encoder={p.im.encoder.model_id}")
    print(f"{'config':24} {'R@5':>6} {'P@5':>6} {'MRR@10':>7} {'nDCG@5':>7} {'p50 ms':>7} {'p95 ms':>7}")
    for n in CONFIGS:
        t = report["configs"][n]["test"]
        print(f"{n:24} {t['recall@5']:6.3f} {t['precision@5']:6.3f} {t['mrr@10']:7.3f} {t['ndcg@5']:7.3f} "
              f"{t['latency_ms_p50']:7.2f} {t['latency_ms_p95']:7.2f}")
    for qs in ("direct", "paraphrase"):
        print(f"\n  TEST / {qs} queries")
        for n in CONFIGS:
            t = report["configs"][n][f"test_{qs}"]
            print(f"  {n:22} n={t['n_queries']:3} R@5={t['recall@5']:.3f} MRR@10={t['mrr@10']:.3f} nDCG@5={t['ndcg@5']:.3f}")
    if report["regression"].get("passed") is False:
        print("REGRESSION:", report["regression"]["failures"])
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
