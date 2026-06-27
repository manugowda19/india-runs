#!/usr/bin/env python3
"""
Entry point: stream candidates.jsonl, score each candidate, output top 100 as CSV.

Usage:
    python run_ranker.py --candidates /path/to/candidates.jsonl --out submission.csv
"""
import argparse
import csv
import heapq
import json
import sys
import time
from pathlib import Path

from files.ranker import compute_final_score, make_reasoning


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", required=True, help="Path to candidates.jsonl")
    ap.add_argument("--out", required=True, help="Output CSV path")
    ap.add_argument("--top", type=int, default=100, help="Top N to output")
    ap.add_argument("--debug", action="store_true", help="Print debug info")
    args = ap.parse_args()

    candidates_path = Path(args.candidates)
    out_path = Path(args.out)

    # Min-heap of size top N. Push (score, cid, c). Pop smallest when full.
    heap = []
    n_processed = 0
    n_disqualified = {"honeypot": 0, "pure_research": 0, "all_consulting": 0, "cv_only": 0}
    t0 = time.time()

    with open(candidates_path, "r") as f:
        for line in f:
            if not line.strip():
                continue
            c = json.loads(line)
            n_processed += 1
            try:
                score, breakdown = compute_final_score(c)
            except Exception as e:
                if args.debug:
                    print(f"Error scoring {c.get('candidate_id')}: {e}", file=sys.stderr)
                continue
            if breakdown.get("disqualified"):
                reason = breakdown.get("reason", "")
                if "honeypot" in reason:
                    n_disqualified["honeypot"] += 1
                elif reason == "pure research":
                    n_disqualified["pure_research"] += 1
                elif reason == "all-consulting career":
                    n_disqualified["all_consulting"] += 1
                elif reason == "CV/speech/robotics only":
                    n_disqualified["cv_only"] += 1
                continue
            # Store the per-candidate breakdown alongside the record so the
            # reasoning step can reference real sub-scores (langchain penalty,
            # experience-band concerns, etc.). The candidate_id is the
            # deterministic tie-break inside the heap.
            entry = (score, c["candidate_id"], c, breakdown)
            if len(heap) < args.top:
                heapq.heappush(heap, entry)
            else:
                if score > heap[0][0]:
                    heapq.heapreplace(heap, entry)

    elapsed = time.time() - t0
    print(f"Processed {n_processed} candidates in {elapsed:.1f}s", file=sys.stderr)
    print(f"Disqualified: {n_disqualified}", file=sys.stderr)
    print(f"Top {args.top} heap size: {len(heap)}", file=sys.stderr)

    # Sort by score desc, then candidate_id asc (deterministic tie-break).
    # We sort on the *rounded* score (4 dp) — the same precision we emit — so
    # that any two scores that print identically are treated as a true tie and
    # ordered by candidate_id ascending. Sorting on the raw score instead can
    # put two formatted-equal rows in cid-descending order and fail the
    # validator's tie-break rule.
    SCORE_DP = 4
    top = sorted(heap, key=lambda x: (-round(x[0], SCORE_DP), x[1]))

    final_rows = []
    for rank, (score, cid, c, breakdown) in enumerate(top, start=1):
        reasoning = make_reasoning(c, score, breakdown)
        final_rows.append({
            "candidate_id": cid,
            "rank": rank,
            "score": f"{round(score, SCORE_DP):.{SCORE_DP}f}",
            "reasoning": reasoning,
        })

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["candidate_id", "rank", "score", "reasoning"])
        w.writeheader()
        for row in final_rows:
            w.writerow(row)

    print(f"Wrote {len(final_rows)} rows to {out_path}", file=sys.stderr)

    if args.debug:
        print("\n=== Top 20 ===", file=sys.stderr)
        for r in final_rows[:20]:
            print(f"  rank {r['rank']:3}  score {r['score']}  {r['candidate_id']}  {r['reasoning'][:140]}", file=sys.stderr)


if __name__ == "__main__":
    main()