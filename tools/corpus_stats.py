"""Part 1 — corpus exploration (not graded code, just numbers for REPORT.md).

    python -m tools.corpus_stats              # print tables
    python -m tools.corpus_stats --md out.md  # also save them as markdown
"""
from __future__ import annotations

import argparse
import re
from collections import Counter, defaultdict
from itertools import combinations

from kb.crawl import load_pages


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def shingles(text: str, n: int = 5) -> set[tuple[str, ...]]:
    w = words(text)
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def table(header: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dup", type=float, default=0.5, help="Jaccard threshold for near-duplicates")
    ap.add_argument("--top", type=int, default=15, help="how many symbols to list")
    ap.add_argument("--md", help="also write the report to this markdown file")
    args = ap.parse_args()

    pages = load_pages()
    for p in pages:
        p["words"] = len(words(p["markdown"]))
    slugs = {p["slug"] for p in pages}
    parts: list[str] = [f"# Corpus stats\n\n{len(pages)} pages, "
                        f"{sum(p['words'] for p in pages):,} words in total."]

    # 1. pages per section
    by_sec: dict[str, list[dict]] = defaultdict(list)
    for p in pages:
        by_sec[p.get("section") or "(none)"].append(p)
    rows = []
    for sec, ps in sorted(by_sec.items(), key=lambda kv: -len(kv[1])):
        w = sorted(p["words"] for p in ps)
        rows.append([sec, len(ps), sum(w), round(sum(w) / len(w)), w[0], w[-1]])
    parts.append("## Pages per section\n\n" + table(
        ["section", "pages", "words", "avg words", "min", "max"], rows))

    # 2. longest / shortest pages
    ranked = sorted(pages, key=lambda p: -p["words"])
    fmt = lambda ps: [[p["slug"], p.get("section", ""), p["words"]] for p in ps]
    parts.append("## Longest pages\n\n" + table(["slug", "section", "words"], fmt(ranked[:5])))
    parts.append("## Shortest pages\n\n" + table(["slug", "section", "words"], fmt(ranked[-5:][::-1])))

    # 3. near-duplicate pages (5-word shingles, Jaccard)
    sh = {p["slug"]: shingles(p["markdown"]) for p in pages}
    sec = {p["slug"]: p.get("section", "") for p in pages}
    dups = sorted(((jaccard(sh[a], sh[b]), a, b) for a, b in combinations(sh, 2)), reverse=True)
    dups = [d for d in dups if d[0] >= args.dup]
    cross = sum(sec[a] != sec[b] for _, a, b in dups)
    parts.append(f"## Near-duplicate pages (Jaccard of 5-word shingles >= {args.dup})\n\n"
                 f"{len(dups)} pairs, {cross} of them across different sections.\n\n"
                 + table(["jaccard", "page A", "page B", "same section?"],
                         [[f"{j:.2f}", a, b, "yes" if sec[a] == sec[b] else "no"] for j, a, b in dups]))

    # 4. API symbols spread over many pages
    sym_pages = Counter(s for p in pages for s in set(p["symbols"]))
    with_sym = sum(1 for p in pages if p["symbols"])
    parts.append(f"## Most widespread API symbols\n\n{len(sym_pages)} distinct symbols; "
                 f"{with_sym}/{len(pages)} pages list at least one; "
                 f"{sum(1 for c in sym_pages.values() if c >= 2)} symbols appear on 2+ pages.\n\n"
                 + table(["symbol", "pages"], sym_pages.most_common(args.top)))

    # 5. link structure (how scattered is the information?)
    inbound = Counter(l for p in pages for l in set(p["links"]) if l in slugs)
    no_out = [p["slug"] for p in pages if not any(l in slugs for l in p["links"])]
    no_in = [p["slug"] for p in pages if inbound[p["slug"]] == 0]
    parts.append("## Link structure\n\n"
                 f"- internal links: {sum(inbound.values())}\n"
                 f"- pages with no outgoing internal link: {len(no_out)}\n"
                 f"- pages nobody links to: {len(no_in)}\n"
                 f"- pages in a prev/next chain: {sum(1 for p in pages if p.get('prev') or p.get('next'))}\n\n"
                 + table(["most linked-to page", "inbound links"], inbound.most_common(5)))

    text = "\n\n".join(parts) + "\n"
    print(text)
    if args.md:
        with open(args.md, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"wrote {args.md}")


if __name__ == "__main__":
    main()
