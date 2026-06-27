# Redrob Hackathon — Senior AI Engineer Candidate Ranker

Ranks the top 100 candidates from `candidates.jsonl` against the released
"Senior AI Engineer — Founding Team" job description.

## Reproduce the submission

CPU-only, no network, standard library only. Runs in ~25s for 100k candidates
(well within the 5 min / 16 GB budget).

```bash
# from the repository root
python rank.py --candidates ./candidates.jsonl --out ./submission.csv
```

Then validate the format:

```bash
python validate_submission.py ./submission.csv
```

## Approach (summary)

`final_score = jd_fit × availability_multiplier`

**jd_fit** is a weighted blend (weights sum to 1.0):

| Signal | Weight | What it captures |
|---|---|---|
| skill_match | 0.26 | JD-aligned skills, tier-weighted, with short-keyword whole-word guards |
| career_fit | 0.24 | title / industry / product-company tenure; title-chaser penalty |
| **freetext_fit** | **0.16** | prose evidence of building retrieval/ranking/recsys & shipping to prod; **catches Tier-5 plain-language candidates and sinks keyword-stuffers** |
| experience_band | 0.09 | 5–9 year sweet spot |
| tenure_quality | 0.06 | not a job-hopper |
| external_validation | 0.06 | GitHub activity, recruiter saves |
| location | 0.05 | Pune/Noida & Tier-1 India, relocation willingness |
| education | 0.04 | institution tier |
| salary_fit | 0.04 | realistic Series-A band |

A LangChain-only-without-deeper-ML penalty (×0.7) is applied per the JD.

**availability_multiplier** (0.1–1.2) stacks engagement signals: open-to-work,
recency, recruiter response rate, notice period, interview completion, etc.
A perfect-on-paper but inactive/unresponsive candidate is down-weighted.

**Hard disqualifiers** (forced to score 0): honeypots (`honeypot_score ≥ 0.5`),
pure-research-without-production, all-consulting-with-no-product-company, and
CV/speech/robotics-without-NLP/IR — all drawn directly from the JD's
"do NOT want" list.

**Honeypot detection** (`files/honeypots.py`) flags internal contradictions:
expert skills with 0 months used, role `duration_months` exceeding the
start→end date span ("8 years at a 3-year-old company"), skill durations
exceeding total experience, overlapping roles, and inflated career totals.

## Files

- `rank.py` — reproduction entrypoint (wrapper).
- `files/run_ranker.py` — streams the pool, keeps a top-100 min-heap, writes CSV.
- `files/ranker.py` — scoring (skills, career, free-text, signals, disqualifiers, reasoning).
- `files/jd_keywords.py` — JD-derived taxonomy and free-text phrase lists.
- `files/honeypots.py` — honeypot contradiction detector.
- `files/explore*.py` — exploratory data-inspection scripts (not part of the pipeline).

## Dependencies

None beyond the Python 3.9+ standard library. See `requirements.txt`.
