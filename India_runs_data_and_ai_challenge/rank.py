#!/usr/bin/env python3
"""
Stage-3 reproduction entrypoint.

Single command to produce the submission CSV from the candidate pool:

    python rank.py --candidates ./candidates.jsonl --out ./submission.csv

This is a thin wrapper around files/run_ranker.py so the documented
reproduction command lives at the repository root, as the submission spec
(Section 10.3) requires. All ranking logic is in the `files` package.

Pure standard library — no network, no GPU, CPU-only, well under the
5-minute / 16 GB budget (~25s for 100k candidates on a laptop).
"""
from files.run_ranker import main

if __name__ == "__main__":
    main()
