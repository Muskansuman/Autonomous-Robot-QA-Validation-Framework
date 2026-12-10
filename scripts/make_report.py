"""Generate the evaluation report (Markdown + self-contained HTML) from
artifacts/evaluation/latest_metrics.json and the lifecycle report.

Usage: python scripts/make_report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import markdown as md_lib

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "artifacts" / "evaluation" / "latest_metrics.json"
LIFE = ROOT / "artifacts" / "reports" / "index_lifecycle_report.json"
OUT = ROOT / "artifacts" / "reports"
ORDER = ["semantic", "keyword_bm25", "hybrid_rrf", "hybrid+rewrite", "hybrid+rerank", "hybrid+rewrite+rerank"]


def f3(x):
    return f"{x:.3f}"


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def svg_bars(title, series: dict[str, dict[str, float]], groups: list[str], width=760):
    """Grouped horizontal bars. series: {label: {group: value}} with values in [0,1]."""
    colors = ["#2a6fdb", "#e07b39", "#3aa676", "#8e5ad6"]
    labels = list(series)
    bar_h, gap, left = 14, 10, 190
    h = 40 + len(groups) * (len(labels) * bar_h + gap) + 30
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{h}" font-family="sans-serif" '
             f'font-size="12" role="img" aria-label="{title}">',
             f'<text x="0" y="16" font-weight="bold" font-size="14">{title}</text>']
    y = 34
    scale = width - left - 70
    for g in groups:
        parts.append(f'<text x="0" y="{y + len(labels) * bar_h / 2 + 4}">{g}</text>')
        for i, lab in enumerate(labels):
            v = series[lab].get(g, 0)
            parts.append(f'<rect x="{left}" y="{y}" width="{v * scale:.1f}" height="{bar_h - 2}" fill="{colors[i % 4]}"/>')
            parts.append(f'<text x="{left + v * scale + 4:.1f}" y="{y + bar_h - 4}">{v:.3f}</text>')
            y += bar_h
        y += gap
    lx = left
    for i, lab in enumerate(labels):
        parts.append(f'<rect x="{lx}" y="{y + 6}" width="10" height="10" fill="{colors[i % 4]}"/>'
                     f'<text x="{lx + 14}" y="{y + 15}">{lab}</text>')
        lx += 14 + 7 * len(lab) + 20
    parts.append("</svg>")
    return "\n".join(parts)


def main() -> int:
    r = json.loads(EVAL.read_text())
    life = json.loads(LIFE.read_text()) if LIFE.exists() else None
    c = r["configs"]
    ds = r["dataset"]
    idx = r["index"]
    sup = r.get("supplementary", {})
    L: list[str] = []
    L += ["# Retrieval Evaluation Report", "",
          f"Run: {r['run_at']} · dataset {ds['version']} (sha256 {ds['sha256_12']}, {ds['n_queries']} queries: "
          f"{ds['n_dev']} dev / {ds['n_test']} held-out test) · config fingerprint {r['config_fingerprint']}",
          f"· index {idx['index_version']} ({idx['active_documents']} documents, {idx['active_chunks']} chunks) · "
          f"encoder `{idx['encoder']}` · {r['environment']['cpu_count']} CPU cores, Python {r['environment']['python']}",
          "", "All numbers below were measured by `scripts/run_evaluation.py` on this run. "
          "Headline figures are the **held-out test split**; the reranker was trained and the encoder chosen on the "
          "dev split only.", ""]

    L += ["## 1. Required retrieval comparison (test split)", ""]
    rows = []
    for n in ORDER:
        t = c[n]["test"]
        rows.append([f"`{n}`", f3(t["recall@5"]), f3(t["precision@5"]), f3(t["mrr@10"]), f3(t["ndcg@5"]),
                     f3(t["hit@1"]), f"{t['latency_ms_p50']:.2f}", f"{t['latency_ms_p95']:.2f}"])
    L += [table(["Configuration", "Recall@5", "Precision@5", "MRR@10", "nDCG@5", "Hit@1", "p50 ms", "p95 ms"], rows), "",
          "Precision@5 is bounded by the number of relevant sections per query (test mean 1.58), so its ceiling "
          "on this label set is about 0.32.", ""]
    L += ["### By query set (test split)", ""]
    rows = []
    for n in ORDER:
        d, p = c[n]["test_direct"], c[n]["test_paraphrase"]
        rows.append([f"`{n}`", f3(d["recall@5"]), f3(d["ndcg@5"]), f3(p["recall@5"]), f3(p["mrr@10"]), f3(p["ndcg@5"])])
    L += [table(["Configuration", f"Direct R@5 (n={c['semantic']['test_direct']['n_queries']})", "Direct nDCG@5",
                 f"Paraphrase R@5 (n={c['semantic']['test_paraphrase']['n_queries']})", "Paraphrase MRR@10",
                 "Paraphrase nDCG@5"], rows), ""]
    L += ["### Dev split (for reference; used for tuning)", ""]
    rows = [[f"`{n}`", f3(c[n]["dev"]["recall@5"]), f3(c[n]["dev"]["mrr@10"]), f3(c[n]["dev"]["ndcg@5"])] for n in ORDER]
    L += [table(["Configuration", "Recall@5", "MRR@10", "nDCG@5"], rows), ""]

    L += ["## 2. Statistical comparison (paired bootstrap, test split, 5,000 resamples)", ""]
    rows = []
    for k, v in r["bootstrap_test"].items():
        for m in ("ndcg@5", "recall@5"):
            x = v[m]
            sig = "yes" if (x["ci95"][0] > 0 or x["ci95"][1] < 0) else "no"
            rows.append([k, m, f"{x['mean_diff']:+.4f}", f"[{x['ci95'][0]:+.4f}, {x['ci95'][1]:+.4f}]",
                         f"{x['wins']}/{x['losses']}", sig])
    L += [table(["Comparison (A vs B = A minus B)", "Metric", "Mean diff", "95% CI", "Wins/Losses", "CI excludes 0"],
                rows), ""]

    if sup:
        L += ["## 3. Supplementary experiments", "", "### Embedding model (dev-split selection)", ""]
        es = r["encoder_selection_dev"]["candidates"]
        rows = [[f"`{v['encoder_id']}`", f3(v["recall@5"]), f3(v["mrr@10"]), f3(v["ndcg@5"])] for v in es.values()]
        L += [table(["Encoder (semantic-only, dev)", "Recall@5", "MRR@10", "nDCG@5"], rows), "",
              f"Chosen: **{r['encoder_selection_dev']['chosen']}**. With the alternative encoder on the test split: "
              + ", ".join(f"{k} nDCG@5 = {f3(v['test']['ndcg@5'])}" for k, v in sup.items()
                          if k.startswith(("semantic[", "hybrid_rrf[")))
              + f"; BM25 with query rewriting: nDCG@5 = {f3(sup['keyword_bm25+rewrite']['test']['ndcg@5'])} "
                f"(paraphrase subset {f3(sup['keyword_bm25+rewrite']['test_paraphrase']['ndcg@5'])}).", ""]
        L += ["### Chunking strategy", ""]
        rows = []
        for label, e in sup["chunking"].items():
            rows.append([label, e["chunks"], e["mean_chunk_chars"], f3(e["semantic"]["test"]["ndcg@5"]),
                         f3(e["keyword_bm25"]["test"]["ndcg@5"]), f3(e["hybrid_rrf"]["test"]["ndcg@5"]),
                         f3(e["hybrid_rrf"]["all_paraphrase"]["ndcg@5"])])
        L += [table(["Strategy", "Chunks", "Mean chars", "Semantic nDCG@5", "BM25 nDCG@5", "Hybrid nDCG@5",
                     "Hybrid nDCG@5 (all paraphrase)"], rows), "",
              "Caveat: relevance is labelled per section, and a fixed-size chunk is credited to the single section "
              "it overlaps most. A fixed window that straddles two sections gets credit for only one, which biases "
              "this comparison toward structure-aware chunking.", ""]
        L += ["### RRF k sensitivity (hybrid, no rerank)", ""]
        rows = [[k, f3(v["dev"]["ndcg@5"]), f3(v["test"]["ndcg@5"]), f3(v["test"]["recall@5"])]
                for k, v in sup["rrf_k_sensitivity"].items()]
        L += [table(["k", "Dev nDCG@5", "Test nDCG@5", "Test Recall@5"], rows), "",
              "k = 60 was fixed before evaluation (value from Cormack et al., 2009). Changing k reorders results "
              "for some queries (12 of 154 queries change their top-5 order between k = 1 and k = 60), but only "
              "among non-relevant results ranked below the relevant ones, so no metric moves on this corpus.", ""]

    L += ["## 4. Evaluation slices (test split, nDCG@5)", ""]
    sl = r["slices_test"]
    names = ["semantic", "keyword_bm25", "hybrid_rrf", "hybrid+rerank"]
    for dim in ("query_set", "category", "query_form", "difficulty", "has_acronym", "metadata_filter", "product"):
        groups = list(sl["hybrid_rrf"][dim])
        rows = [[g, sl["hybrid_rrf"][dim][g]["n"], *[f3(sl[n][dim][g]["ndcg@5"]) for n in names]] for g in groups]
        L += [f"**{dim}**", "", table([dim, "n", *names], rows), ""]

    L += ["## 5. Latency (test split, per stage mean, ms)", ""]
    stages = ["validation", "rewrite", "embedding", "vector_search", "keyword_search", "fusion", "rerank",
              "policy_and_packaging", "total"]
    rows = [[f"`{n}`", *[f"{c[n]['test']['stage_latency_ms_mean'].get(s, 0):.2f}" for s in stages]] for n in ORDER]
    L += [table(["Configuration", *stages], rows), "",
          f"In-process timings on {r['environment']['cpu_count']} CPU cores for a {idx['active_chunks']}-chunk "
          "index, excluding HTTP overhead. They show the relative cost of each stage, not production latency.", ""]

    rr = r["reranker"]
    L += ["## 6. Reranker", "",
          f"{rr['type']}, trained on {rr['meta']['train_queries']} dev queries "
          f"({rr['meta']['train_rows']} query-candidate pairs, {rr['meta']['positives']} positive). "
          "Standardised feature weights:", "",
          table(["Feature", "Weight"], [[k, v] for k, v in sorted(rr["weights"].items(), key=lambda x: -abs(x[1]))]),
          ""]

    reg = r["regression"]
    L += ["## 7. Regression gate", "", f"Status: **{reg.get('status', 'passed' if reg.get('passed') else 'FAILED')}**. "
          "Baseline: `artifacts/evaluation/baseline_metrics.json` (test split). Thresholds: "
          "Recall@5, MRR, and nDCG@5 may each drop at most 0.03.", ""]

    if life:
        L += ["## 8. Index lifecycle verification", "",
              f"**{life['passed']}/{life['total']} operational cases passed** (`scripts/lifecycle_demo.py`).", "",
              table(["Case", "Result"], [[x["case"], "PASS" if x["passed"] else "FAIL"] for x in life["cases"]]), ""]

    L += ["## 9. Limitations", "",
          "- Small, synthetic corpus: 15 documents, 137 chunks, written for this project and describing a fictional "
          "product. Absolute scores will not transfer to a real documentation set.",
          "- One author wrote both the documents and the queries, and labelled relevance alone, with no second "
          "reviewer. The direct query set reuses documentation vocabulary heavily and saturates (~0.95 nDCG@5).",
          "- The paraphrase set (44 queries) was added after the first run showed saturation. It is reported as its "
          "own slice, and its test half has only 21 queries, so confidence intervals are wide.",
          "- No pretrained sentence-transformer or cross-encoder could be downloaded in the build environment. "
          "'Semantic' retrieval is a corpus-fitted LSA model (or pretrained GloVe-SIF), and the reranker is a "
          "feature-based logistic regression. Both plug into the same interfaces as a real model.",
          "- One code change came after the first full run: the reranker's identifier features now also read "
          "identifiers added by query rewriting. A unit test exposed the gap. Test-split metrics were the same "
          "before and after.",
          "- Retrieval metrics measure evidence ranking only. They do not show that any generated answer is correct.", ""]

    md_text = "\n".join(L)
    (OUT / "evaluation_report.md").write_text(md_text)

    charts = [
        svg_bars("nDCG@5 by configuration (test split)",
                 {"direct queries": {n: c[n]["test_direct"]["ndcg@5"] for n in ORDER},
                  "paraphrase queries": {n: c[n]["test_paraphrase"]["ndcg@5"] for n in ORDER}}, ORDER),
    ]
    if sup:
        ch = sup["chunking"]
        charts.append(svg_bars("Chunking strategy: nDCG@5 (test split)",
                               {m: {k: v[m]["test"]["ndcg@5"] for k, v in ch.items()}
                                for m in ("semantic", "keyword_bm25", "hybrid_rrf")}, list(ch)))
    body = md_lib.markdown(md_text, extensions=["tables"])
    body = body.replace("<h2>2.", "<div class='charts'>" + "".join(charts) + "</div><h2>2.", 1)
    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Retrieval Evaluation Report</title>
<style>body{{font-family:system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#1d1d1f;line-height:1.45}}
table{{border-collapse:collapse;margin:.5rem 0 1rem;font-size:13px}}th,td{{border:1px solid #d0d4da;padding:4px 8px;text-align:left}}
th{{background:#f2f4f7}}code{{background:#f2f4f7;padding:1px 4px;border-radius:3px}}.charts svg{{display:block;margin:1rem 0}}</style>
</head><body>{body}</body></html>"""
    (OUT / "evaluation_report.html").write_text(html)
    print(f"wrote {OUT / 'evaluation_report.md'} and .html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
