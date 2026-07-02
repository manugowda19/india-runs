"""
Honeypot detection — candidates with subtly impossible profiles.

Per redrob_signals_doc and submission_spec section 7, honeypots have:
- 8 years of experience at a company founded 3 years ago (career timeline math)
- "expert" proficiency in 10 skills with 0 years used (skill/duration mismatch)
- Other internal contradictions

We detect honeypots with multiple signals and combine them into a single
"honeypot_score" — higher = more suspicious. A score above a threshold
means we should disqualify (set to 0).
"""
from datetime import datetime
from itertools import combinations


def _months_between(start: str, end) -> int:
    """Return approximate months between start and end (end may be None)."""
    s = datetime.fromisoformat(start)
    e = datetime.fromisoformat(end) if end else datetime(2026, 6, 20)
    return max(0, (e.year - s.year) * 12 + (e.month - s.month))


def compute_honeypot_score(c) -> float:
    """
    Return a suspiciousness score in [0, 1]. 1.0 = definitely honeypot.

    Heuristics (any of which raises the score):
    - 3+ 'expert' skills with duration_months == 0
    - 5+ skills marked 'expert' with duration < 6 months
    - Multiple (>=2) overlapping career roles (timeline math violation)
    - Years of experience vs sum(career durations) mismatch by > 24 months
      while having 5+ AI tools listed
    - Junior profile (<3 yoe) with 4+ 'expert' AI skills
    - Very high concentration of must-have AI keywords but no Python skill at all
      AND career in clearly unrelated field
    """
    score = 0.0
    p = c["profile"]
    skills = c["skills"]
    career = c["career_history"]
    yoe = p["years_of_experience"]

    # 1. Skill/duration contradictions
    expert_zero = sum(1 for s in skills if s["proficiency"] == "expert" and s.get("duration_months", 0) == 0)
    expert_short = sum(1 for s in skills if s["proficiency"] == "expert" and s.get("duration_months", 0) < 6)
    total_expert = sum(1 for s in skills if s["proficiency"] == "expert")
    if expert_zero >= 3:
        score = max(score, 0.95)
    if expert_short >= 4:
        score = max(score, 0.7)
    if yoe < 3 and total_expert >= 4 and expert_short >= 3:
        score = max(score, 0.9)

    # 2. Career timeline contradictions
    sum_durations = sum(_months_between(ch["start_date"], ch["end_date"]) for ch in career)
    declared_months = yoe * 12
    # Note: declared yoe vs sum_durations can differ legitimately because of gaps,
    # but if yoe * 12 > sum_durations by a lot AND skills are unrealistic, flag.
    if declared_months > sum_durations + 36 and total_expert >= 4:
        score = max(score, 0.6)

    # 3. Overlapping roles (multiple simultaneous jobs that don't add up)
    overlaps = 0
    for a, b in combinations(career, 2):
        a_start, a_end = a["start_date"], a["end_date"] or "9999-12-31"
        b_start, b_end = b["start_date"], b["end_date"] or "9999-12-31"
        if max(a_start, b_start) < min(a_end, b_end):
            overlaps += 1
    if overlaps >= 2:
        score = max(score, 0.5)

    # 4. AI-heavy skills with zero Python and unrelated career
    ai_heavy = sum(1 for s in skills if s.get("proficiency") in ("expert", "advanced")
                   and s.get("duration_months", 0) > 0)
    has_python = any(s["name"].lower() == "python" for s in skills)
    title = p["current_title"].lower()
    if ai_heavy >= 5 and not has_python:
        # No Python but claiming 5+ advanced AI skills is suspicious
        score = max(score, 0.4)

    # 5. Per-role duration vs. actual date span.
    # Catches the classic "8 years at a company founded 3 years ago" trap:
    # the stated duration_months is far larger than the start->end span.
    for ch in career:
        span = _months_between(ch["start_date"], ch.get("end_date"))
        stated = ch.get("duration_months", 0)
        if stated > span + 18:  # >1.5y more than the dates allow
            score = max(score, 0.85)
            break

    # 6. Skill used far longer than the candidate has worked.
    # Skill duration can legitimately exceed yoe a little (used while studying,
    # rounded yoe), so we only flag egregious cases: a skill claimed to be used
    # 4+ years beyond the candidate's entire career. That is impossible.
    yoe_months = yoe * 12 + 48
    for s in skills:
        if s.get("duration_months", 0) > yoe_months:
            score = max(score, 0.8)
            break

    # 7. Sum of role durations far exceeds total experience.
    # Inflated career: claiming more months across roles than years of
    # experience allow (beyond what overlaps/gaps could explain).
    sum_stated = sum(ch.get("duration_months", 0) for ch in career)
    if sum_stated > yoe * 12 + 30 and len(career) >= 2:
        score = max(score, 0.6)

    return min(score, 1.0)


def is_honeypot(c) -> bool:
    return compute_honeypot_score(c) >= 0.5