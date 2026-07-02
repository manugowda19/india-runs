# Redrob Hackathon v4 — Senior AI Engineer Candidate Ranker

> Rank the **top 100 of 100,000** candidates for the *"Senior AI Engineer — Founding Team"*
> job description, and emit a spec-compliant CSV with a grounded, per-candidate rationale.

A fully **interpretable, CPU-only, standard-library** ranking pipeline. No GPU, no network,
no hosted LLM calls — every score decomposes into named sub-scores, and every line of the
`reasoning` column is grounded in facts actually present in the candidate's profile.

**Verified:** 100k candidates ranked in **~49 s** using **~16 MB RAM**, **0 honeypots** in
the top 100, `validate_submission.py` → *"Submission is valid."*

---

## Quick start

```bash
# 1. Install (nothing to install — standard library only)
python -m pip install -r requirements.txt   # no-op; documents the zero-dependency policy

# 2. Produce the submission from the candidate pool
python rank.py --candidates ./candidates.jsonl --out ./submission/submission.csv

# 3. Validate the output against the challenge rules
python validate_submission.py ./submission/submission.csv
```

> `candidates.jsonl` (~465 MB) is **not** committed — it exceeds GitHub's file-size limit.
> Place the challenge-provided file at the repository root (or pass any path via `--candidates`).

---

## Repository layout

```
.
├── rank.py                     # Reproduction entrypoint (thin wrapper; spec §10.3)
├── validate_submission.py      # Official format validator (provided)
├── requirements.txt            # Zero third-party dependencies (stdlib only)
│
├── src/                        # Ranking pipeline (the engineering)
│   ├── run_ranker.py           #   Streams the pool, top-100 min-heap, deterministic tie-break, CSV writer
│   ├── ranker.py               #   All scoring: skills, career, free-text, availability, disqualifiers, reasoning
│   ├── jd_keywords.py          #   JD-derived taxonomy (must-have / strong / supportive / negative)
│   └── honeypots.py            #   Contradiction-based honeypot detector
│
├── submission/
│   └── submission.csv          # Final ranked top-100 (rename to <team_id>.csv before upload)
│
└── challenge/                  # Organizer-provided bundle (JD, spec, schema, samples)
    ├── job_description.docx
    ├── submission_spec.docx
    ├── redrob_signals_doc.docx
    ├── candidate_schema.json
    ├── sample_candidates.json
    ├── sample_submission.csv
    └── submission_metadata_template.yaml
```

---

## The challenge

| Item | Detail |
|---|---|
| **Task** | Rank the top 100 of 100,000 candidates for the JD. Rank 1 = best fit. Do not rank 101+. |
| **Output** | UTF-8 CSV, columns `candidate_id,rank,score,reasoning`; 100 data rows + header. |
| **Rules** | Each rank 1–100 used once; each `candidate_id` unique and in-pool; `score` non-increasing with rank; ties broken by `candidate_id` ascending. |
| **Compute** | ≤ 5 min wall-clock, ≤ 16 GB RAM, **CPU only**, **no network**, ≤ 5 GB disk. Reproduced in a sandboxed Docker container at Stage 3. |
| **Scoring** | `0.50·NDCG@10 + 0.30·NDCG@50 + 0.15·MAP + 0.05·P@10` against a hidden ground truth. |
| **Reasoning** | Heavily weighted at Stage 4 manual review: cite **specific** profile facts, connect to **JD** requirements, acknowledge **concerns**, never **hallucinate**, and **vary** row to row. |
| **Traps** | Adversarial dataset — keyword stuffers, plain-language "Tier-5" candidates, behavioral twins, and ~80 **honeypots**. A submission with **>10 % honeypots** in the top 100 is disqualified. |

The JD's explicit **"do NOT want"** list drives the disqualifiers: pure research (no
production), LangChain-only without deeper ML, all-consulting careers with no product-company
experience, CV/speech/robotics without NLP/IR, and title-chasers.

---

## Approach

The scoring model is deliberately a **fast, interpretable feature ranker** rather than an
LLM-per-candidate call — exactly the latency-quality tradeoff the spec asks for. An LLM
call per candidate cannot scale to a 200k production pool inside the 5-minute CPU budget.

```
final_score = jd_fit × availability_multiplier
```

### `jd_fit` — weighted blend (weights sum to 1.0)

| Signal | Weight | What it captures |
|---|---:|---|
| `skill_match` | 0.26 | JD-aligned skills, tier-weighted (must-have / strong / supportive), whole-word guards for short keywords, negative-keyword penalty |
| `career_fit` | 0.24 | Title alignment, industry mix, product-company tenure; **title-chaser penalty** for short average tenure across many roles |
| **`freetext_fit`** | **0.16** | Prose evidence (summary + role descriptions) of building retrieval/ranking/recsys and shipping to production. **Surfaces plain-language Tier-5 candidates and sinks keyword-stuffers** whose prose reveals a non-AI job |
| `experience_band` | 0.09 | 5–9 year sweet spot, decaying outside the band |
| `tenure_quality` | 0.06 | Not a job-hopper (avg tenure ≥ ~2 yrs) |
| `external_validation` | 0.06 | GitHub activity, recruiter saves |
| `location` | 0.05 | Pune/Noida (offices) > other Tier-1 India > willing-to-relocate |
| `education` | 0.04 | Institution tier (tier_1 … tier_4) |
| `salary_fit` | 0.04 | Realistic Series-A band (~20–55 LPA) |

A **LangChain-only-without-deeper-ML** penalty (×0.7) is applied per the JD: LangChain but
neither pre-LLM ML depth (XGBoost, BM25, Elasticsearch, LSTM, …) nor deep frameworks
(PyTorch / TF / HF) is demoted.

### `availability_multiplier` (0.1–1.2)

Stacks behavioral signals from `redrob_signals`: open-to-work, last-active recency, recruiter
response rate, notice period, interview completion, GitHub, recruiter saves, verified contact,
LinkedIn. A perfect-on-paper but inactive/unresponsive candidate is down-weighted — engagement
predicts actual hireability.

### Hard disqualifiers (forced `score = 0`)

- **Honeypots** — `honeypot_score ≥ 0.5` (contradiction heuristics, see `src/honeypots.py`).
- **Pure research** without any production deployment.
- **All-consulting** career with no product-company experience.
- **CV/speech/robotics** with no NLP/IR exposure.

### Honeypot detection (`src/honeypots.py`)

Combines contradiction heuristics into a `[0,1]` suspiciousness score: expert skills with
**0 months** used, role `duration_months` exceeding the start→end span ("8 years at a
3-year-old company"), skill durations exceeding total experience, overlapping simultaneous
roles, AI-heavy skills with no Python, and inflated career totals.

### Grounded reasoning (`make_reasoning` in `src/ranker.py`)

A 2-sentence, **profile-grounded** justification that only names skills/companies actually in
the candidate's record (no hallucination), notes prior product companies, and surfaces real
concerns (long notice, inactivity, low response rate, LangChain-heaviness, off-band experience)
so the tone matches the rank.

---

## Verified run (full 100k pool, this machine)

```
Processed 100000 candidates in ~49s
Disqualified: {honeypot: 53, pure_research: 0, all_consulting: 9740, cv_only: 628}
Wrote 100 rows  →  validate_submission.py: "Submission is valid."
Peak RAM ~16 MB  ·  0 honeypots in top 100  ·  98/100 distinct scores  ·  100/100 unique reasonings
```

Well within the 5-min / 16 GB / CPU-only budget. The pipeline streams the file line by line
and keeps a size-100 min-heap, so memory stays flat regardless of pool size.

---

## Design rationale

1. **Read the prose, not just the skill chips** (`freetext_fit`) — plain-language strong
   candidates surface; keyword-stuffers sink.
2. **Treat engagement as a multiplier** (per the signals doc) — availability is part of fit.
3. **Encode the JD's "do NOT want" list as hard disqualifiers**, and screen honeypots to stay
   well under the 10 % disqualification threshold.
4. **Stay fully interpretable and reproducible** — every score decomposes into named
   sub-scores, which also feeds the non-hallucinated reasoning column.

## Reproducibility & dependencies

- **Python 3.9+**, **standard library only** — no third-party packages, no GPU, no network.
- Deterministic: the same pool produces a byte-identical ranking (scores rounded to 4 dp,
  ties broken by `candidate_id` ascending).
