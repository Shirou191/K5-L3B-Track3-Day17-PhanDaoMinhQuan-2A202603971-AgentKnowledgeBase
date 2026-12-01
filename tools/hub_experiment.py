"""Part 6 experiment — what does the hub cut-off in graph_rag.expand() buy us?

    python -m tools.hub_experiment                   # structure for all questions + answers on the hard ones
    python -m tools.hub_experiment --no-llm          # structure only (free)
    python -m tools.hub_experiment --ids q11,q17     # answer/judge only these questions

Structure (no LLM): subgraph size, facts kept, context tokens and page recall per HUB_DEGREE.
Answers (LLM, cached): GraphRAG answer + the benchmark judge for the default cut-off vs none.
"""
from __future__ import annotations

import argparse
import math
from statistics import mean

from kb import graph_rag, llm
from kb.benchmark import judge, load_questions, page_recall

HARD = {"multi_hop", "cross_component", "conflict"}


def run_structure(q: dict, g) -> dict:
    start = graph_rag.seeds(q["question"], g)
    nodes, edges = graph_rag.expand(g, start)
    context, pages = graph_rag.textualize(g, q["question"], nodes, edges)
    return {"nodes": len(nodes), "edges": len(edges), "tokens": llm.approx_tokens(context),
            "recall": page_recall(pages, q["gold_pages"]), "pages": pages}


def fmt_cut(c: float) -> str:
    return "none" if math.isinf(c) else str(int(c))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cuts", default="20,40,80,inf", help="HUB_DEGREE values for the structure table")
    ap.add_argument("--answer-cuts", default="40,inf", help="HUB_DEGREE values to answer + judge")
    ap.add_argument("--ids", help="comma-separated question ids to answer (default: the hard types)")
    ap.add_argument("--no-llm", action="store_true")
    args = ap.parse_args()

    g = graph_rag.graph()
    qs = load_questions()
    default = graph_rag.HUB_DEGREE
    hubs = sum(1 for n in g if g.degree(n) > default)
    print(f"graph: {g.number_of_nodes()} nodes, {g.number_of_edges()} edges; "
          f"{hubs} nodes have degree > {default} (default HUB_DEGREE)\n")

    # ------------------------------------------------------------ structure, all questions
    cuts = [float(c) for c in args.cuts.split(",")]
    print("## Subgraph per HUB_DEGREE (mean over all", len(qs), "questions)\n")
    print("| HUB_DEGREE | nodes | edges | context tokens | page recall |")
    print("|---|---|---|---|---|")
    per_q: dict[float, dict[str, dict]] = {}
    for c in cuts:
        graph_rag.HUB_DEGREE = c
        rows = {q["id"]: run_structure(q, g) for q in qs}
        per_q[c] = rows
        rec = [r["recall"] for r in rows.values() if r["recall"] is not None]
        print(f"| {fmt_cut(c)} | {mean(r['nodes'] for r in rows.values()):.0f} | "
              f"{mean(r['edges'] for r in rows.values()):.0f} | "
              f"{mean(r['tokens'] for r in rows.values()):.0f} | {mean(rec):.0%} |")
    graph_rag.HUB_DEGREE = default

    if args.no_llm:
        return

    # ------------------------------------------------------------ answers, hard questions
    ids = set(args.ids.split(",")) if args.ids else None
    hard = [q for q in qs if (q["id"] in ids if ids else q["type"] in HARD)]
    acuts = [float(c) for c in args.answer_cuts.split(",")]
    print(f"\n## Answer quality on {len(hard)} questions ({', '.join(q['id'] for q in hard)})\n")
    head = " | ".join(f"cut={fmt_cut(c)} nodes / tokens / recall / score" for c in acuts)
    print(f"| id | type | {head} |")
    print("|---|---|" + "---|" * len(acuts))
    totals = {c: [] for c in acuts}
    reasons = []
    for q in hard:
        cells = []
        for c in acuts:
            graph_rag.HUB_DEGREE = c
            out = graph_rag.answer(q["question"])
            j = judge(q, out["answer"])
            totals[c].append(j["score"])
            rec = page_recall(out["pages"], q["gold_pages"])
            cells.append(f"{out['subgraph']['nodes']} / {out['context_tokens']} / "
                         f"{'-' if rec is None else f'{rec:.2f}'} / {j['score']}")
            reasons.append((q["id"], fmt_cut(c), j["score"], j.get("reason", "")))
        print(f"| {q['id']} | {q['type']} | " + " | ".join(cells) + " |")
    graph_rag.HUB_DEGREE = default
    print("| **total** | | " + " | ".join(f"score {sum(totals[c]):.1f}/{len(hard)}" for c in acuts) + " |")

    print("\n## Judge reasons\n")
    for qid, c, s, r in reasons:
        print(f"- {qid} cut={c} score={s}: {r}")


if __name__ == "__main__":
    main()
