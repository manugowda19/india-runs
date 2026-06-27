"""
Main ranking pipeline for the Senior AI Engineer — Founding Team role.

Computes a composite score for each candidate using:

  final_score = jd_fit_score * availability_multiplier

where:
  - jd_fit_score (0..1) is a weighted blend of:
      * skill_match: how many JD-aligned keywords are present, weighted by tier
      * career_fit: title + industry + tenure pattern at product companies
      * experience_band: years_of_experience sweet spot match (5-9)
      * tenure_quality: not a job-hopper (avg tenure >= 2 years)
      * education_tier: tier_1 / tier_2 boost
      * location_match: Tier-1 Indian city OR willing_to_relocate
      * external_validation: github activity, open-source
      * minus disqualifiers: pure research, all-consulting, etc.
  - availability_multiplier (0..1.2):
      * open_to_work_flag, recent last_active, response_rate,
        interview_completion_rate, saved_by_recruiters_30d,
        low notice_period, github activity, verified contact info

The scorer also applies:
  - Honeypot penalty: honeypot_score >= 0.5 -> final_score = 0
  - Pure-research disqualifier: career in pure research -> final_score = 0
  - All-consulting disqualifier: only TCS/Infy/Wipro/etc. AND no product-company
    prior experience -> final_score = 0

Then returns a sorted top-100 list with reasoning strings.
"""
import csv
import json
import sys
import time
from datetime import datetime
from typing import Iterable, List, Tuple

from files.honeypots import compute_honeypot_score
from files.jd_keywords import (
    CONSULTING_COMPANIES,
    FREETEXT_EVAL_PHRASES,
    FREETEXT_PRODUCT_PHRASES,
    FREETEXT_STRONG_PHRASES,
    FREETEXT_STUFFER_PHRASES,
    MUST_HAVE_KEYWORDS,
    NEGATIVE_KEYWORDS,
    PRODUCT_INDUSTRIES,
    STRONG_KEYWORDS,
    SUPPORTIVE_KEYWORDS,
    TIER1_INDIAN_CITIES,
)

TODAY = datetime(2026, 6, 20)
PROFICIENCY_WEIGHT = {"beginner": 1, "intermediate": 2, "advanced": 3, "expert": 4}
SALARY_MIN_LPA = 10.0   # JD says "Senior AI Engineer" — bottom of band
SALARY_MAX_LPA = 80.0   # Top of band; above this is probably misaligned


# ----------------------------------------------------------------------------
# Skill matcher
# ----------------------------------------------------------------------------

def _normalize(s: str) -> str:
    """Normalize a skill name for matching: lowercase, replace hyphens/underscores with spaces."""
    return (s or "").lower().replace("-", " ").replace("_", " ").strip()


# Pre-normalize keyword groups once at module load.
# NOTE: this must come *after* _normalize is defined, otherwise importing the
# module raises NameError at load time.
def _norm_group(g):
    return {grp: [_normalize(kw) for kw in kws] for grp, kws in g.items()}


MUST_HAVE_KW = _norm_group(MUST_HAVE_KEYWORDS)
STRONG_KW = _norm_group(STRONG_KEYWORDS)
SUPPORTIVE_KW = _norm_group(SUPPORTIVE_KEYWORDS)
NEGATIVE_KW = _norm_group(NEGATIVE_KEYWORDS)


def _name_in(name: str, keyword: str) -> bool:
    """Substring match on lowercased skill name. Avoid false positives like 'python' in 'pythonic'."""
    n = _normalize(name)
    kw = _normalize(keyword)
    if len(kw) <= 4 and kw.isalpha():
        # Whole-word match for short keywords
        return (" " + n + " ").__contains__(" " + kw + " ")
    return kw in n


def _match_keywords(skill_names, keyword_groups) -> dict:
    """For each group in keyword_groups, count how many skills match at least one keyword in that group.
    Returns: {group_name: count}

    Optimization: keyword_groups is assumed to be either a pre-normalized dict
    (values are lists of already-normalized keywords) or a raw dict that we
    normalize on first call. We cache the normalized version.
    """
    matches = {}
    for group, kws in keyword_groups.items():
        seen = 0
        for n in skill_names:
            # n is already normalized by the caller
            if any(_match_one(n, kw) for kw in kws):
                seen += 1
        matches[group] = seen
    return matches


def _match_one(n: str, kw: str) -> bool:
    """Match a normalized skill name n against a normalized keyword kw.
    Short alphabetic keywords require whole-word match to avoid false positives.
    """
    if len(kw) <= 4 and kw.replace(" ", "").isalpha():
        return (" " + n + " ").__contains__(" " + kw + " ")
    return kw in n


def skill_match_score(c) -> float:
    """Returns 0..1 score reflecting how well the candidate's skill set fits the JD."""
    skills = c["skills"]
    # Pre-normalize all skill names once
    norm_names = [_normalize(s["name"]) for s in skills]
    matches = _match_keywords(norm_names, MUST_HAVE_KW)
    strong_matches = _match_keywords(norm_names, STRONG_KW)
    support_matches = _match_keywords(norm_names, SUPPORTIVE_KW)
    neg_matches = _match_keywords(norm_names, NEGATIVE_KW)

    # Sum weighted hits
    must_have_hits = sum(matches.values())
    strong_hits = sum(strong_matches.values())
    support_hits = sum(support_matches.values())
    neg_hits = sum(neg_matches.values())

    # Boost if the candidate's *best* skills (top proficiency + longest duration) align with JD
    top_skills = sorted(
        skills,
        key=lambda s: (PROFICIENCY_WEIGHT.get(s["proficiency"], 0),
                       s.get("duration_months", 0)),
        reverse=True,
    )[:8]
    top_names = [_normalize(s["name"]) for s in top_skills]
    # Pre-flatten MUST_HAVE_KW into a list of normalized keywords
    must_have_kws_flat = [kw for kws in MUST_HAVE_KW.values() for kw in kws]
    top_match = sum(
        1 for n in top_names if any(_match_one(n, kw) for kw in must_have_kws_flat)
    )

    # Weighted score: must-have hits carry the most weight
    raw = (
        0.35 * min(must_have_hits, 4) / 4.0
        + 0.30 * min(strong_hits, 6) / 6.0
        + 0.15 * min(support_hits, 6) / 6.0
        + 0.20 * min(top_match, 4) / 4.0
    )
    # Penalty for negative keywords (e.g., pure frontend, pure CV/robotics)
    raw -= 0.15 * min(neg_hits, 5) / 5.0

    return max(0.0, min(raw, 1.0))


# ----------------------------------------------------------------------------
# Career / title / industry fit
# ----------------------------------------------------------------------------

def _company_is_consulting(name: str) -> bool:
    n = (name or "").lower()
    return any(c in n for c in CONSULTING_COMPANIES)


def _company_is_product_like(industry: str, company_size: str) -> bool:
    """Crude product-company detector. Used to soften the 'all-consulting' disqualifier."""
    if industry.lower() in PRODUCT_INDUSTRIES:
        return True
    # Big companies are usually product-like even if industry is generic
    if company_size in ("1001-5000", "5001-10000", "10001+"):
        return True
    return False


def career_fit_score(c) -> float:
    """Score based on title alignment + industry mix + tenure pattern.

    Returns:
      - positive score 0..1 for product-company ML/AI careers
      - 0 (hard zero) if all-consulting with no product-company experience
      - reduced score for purely research careers
    """
    p = c["profile"]
    title = (p["current_title"] or "").lower()
    cur_company = p["current_company"]
    cur_industry = (p["current_industry"] or "").lower()
    cur_company_size = p["current_company_size"]

    career = c["career_history"]

    # 1. Title alignment
    title_ai_score = 0.0
    if any(k in title for k in ["ai engineer", "ai research engineer", "machine learning engineer", "ml engineer", "applied ml", "applied scientist"]):
        title_ai_score = 0.95
    elif "data scientist" in title or "nlp engineer" in title or "research engineer" in title:
        title_ai_score = 0.70
    elif "software engineer" in title or "backend" in title or "full stack" in title:
        title_ai_score = 0.40
    elif "data engineer" in title or "mlops" in title or "ml platform" in title:
        title_ai_score = 0.60
    elif "cloud" in title or "devops" in title or "infrastructure" in title:
        title_ai_score = 0.30
    elif "frontend" in title:
        title_ai_score = 0.15
    elif "research" in title and "engineer" not in title:
        title_ai_score = 0.25  # pure research = lower
    elif any(k in title for k in ["hr manager", "marketing manager", "graphic designer", "civil engineer", "mechanical engineer", "accountant", "content writer", "sales", "customer support", "operations manager", "project manager", "business analyst"]):
        # These are the classic trap titles; even with AI skills, they're keyword stuffers
        title_ai_score = 0.05
    else:
        title_ai_score = 0.30  # unknown — give some benefit of the doubt

    # 2. Industry alignment (current)
    industry_score = 0.0
    if cur_industry in PRODUCT_INDUSTRIES:
        industry_score = 1.0
    elif cur_industry in ("software",):
        industry_score = 0.7
    elif cur_industry in ("manufacturing", "paper products", "conglomerate"):
        industry_score = 0.3
    elif cur_industry in ("it services", "consulting"):
        industry_score = 0.25
    else:
        industry_score = 0.5

    # 3. Product-company experience (not consulting-only)
    companies = [ch["company"] for ch in career] + [cur_company]
    industries = [ch["industry"] for ch in career] + [cur_industry]
    sizes = [ch["company_size"] for ch in career] + [cur_company_size]

    n_product_roles = sum(1 for ind, sz in zip(industries, sizes) if _company_is_product_like(ind, sz))
    n_consulting_roles = sum(1 for co in companies if _company_is_consulting(co))

    # Tenure at product companies (years)
    product_months = 0
    consulting_months = 0
    for ch in career:
        end = ch["end_date"] or "2026-06-20"
        s = datetime.fromisoformat(ch["start_date"])
        e = datetime.fromisoformat(end)
        dur = max(0, (e.year - s.year) * 12 + (e.month - s.month))
        if _company_is_product_like(ch["industry"], ch["company_size"]):
            product_months += dur
        if _company_is_consulting(ch["company"]):
            consulting_months += dur

    # Career score: weighted blend
    score = (
        0.40 * title_ai_score
        + 0.20 * industry_score
        + 0.25 * min(n_product_roles, 4) / 4.0
        + 0.15 * min(product_months / 60.0, 1.0)  # 5 years at product companies = full
    )

    # 4. Title-chaser penalty (per JD)
    # If avg career duration < 18 months and many roles, demote.
    if career:
        avg_tenure_months = sum(ch["duration_months"] for ch in career) / len(career)
        if avg_tenure_months < 18 and len(career) >= 3:
            score *= 0.7

    return max(0.0, min(score, 1.0))


def is_pure_research(c) -> bool:
    """Returns True if candidate is in pure-research with no production deployment.

    Per JD: 'If you've spent your career in pure research environments
    (academic labs, research-only roles) without any production deployment —
    we will not move forward.'
    """
    p = c["profile"]
    title = (p["current_title"] or "").lower()
    if "research scientist" in title and "engineer" not in title:
        # Research Scientist (non-engineer) is most likely pure research
        # Check if any career role was clearly production
        product_roles = sum(1 for ch in c["career_history"]
                            if _company_is_product_like(ch["industry"], ch["company_size"]))
        if product_roles == 0:
            return True
    if "phd" in (p.get("summary") or "").lower() and "production" not in (p.get("summary") or "").lower():
        # PhD without 'production' mentions
        # But this can be a false positive — only flag if the career is academic
        industries = [ch["industry"].lower() for ch in c["career_history"]]
        if all(ind in ("research", "academic", "education") for ind in industries):
            return True
    return False


def is_all_consulting(c) -> bool:
    """Returns True if every company in the career is a consulting firm.

    Per JD: 'People who have only worked at consulting firms in their entire career.'
    """
    p = c["profile"]
    companies = [ch["company"] for ch in c["career_history"]] + [p["current_company"]]
    companies = [co for co in companies if co]
    if not companies:
        return False
    return all(_company_is_consulting(co) for co in companies)


def is_cv_speech_robotics_only(c) -> bool:
    """Returns True if the candidate is exclusively CV/speech/robotics with no NLP/IR.

    Per JD: 'People whose primary expertise is computer vision, speech, or
    robotics without significant NLP/IR exposure.'
    """
    skills = c["skills"]
    norm_names = [_normalize(s["name"]) for s in skills]
    cv_kws = NEGATIVE_KW.get("cv_speech_robotics_only", [])
    cv_count = sum(1 for n in norm_names if any(kw in n for kw in cv_kws))
    nlp_ir_kws = [
        "nlp", "natural language", "information retrieval", "embedding", "rag",
        "sentence transformer", "bge", "e5", "vector search", "semantic search",
        "retrieval", "search system", "rank", "llm", "transformer", "bert",
    ]
    nlp_ir_kws_norm = [_normalize(k) for k in nlp_ir_kws]
    nlp_ir_count = sum(1 for n in norm_names if any(kw in n for kw in nlp_ir_kws_norm))
    return cv_count >= 3 and nlp_ir_count == 0


def is_langchain_only(c) -> bool:
    """Returns True if candidate's AI experience is mostly LangChain + OpenAI API.

    Per JD: 'If your AI experience consists primarily of recent (under 12 months)
    projects using LangChain to call OpenAI — we will probably not move forward,
    unless you can demonstrate substantial pre-LLM-era ML production experience.'

    A candidate is "LangChain only" if they have LangChain in their skills AND
    lack *both* deeper ML infrastructure (PyTorch/TensorFlow/HuggingFace) AND
    classic IR/ML signal (Elasticsearch, BM25, Learning to Rank, etc.). Having
    vector DBs or sentence-transformers is not enough to clear this — those
    can be bolted onto LangChain. We require pre-LLM-era ML depth.
    """
    skills = c["skills"]
    skill_names_lower = {_normalize(s["name"]) for s in skills}
    has_langchain = "langchain" in skill_names_lower
    if not has_langchain:
        return False
    pre_llm_indicators = {
        "xgboost", "lightgbm", "catboost", "random forest", "svm",
        "logistic regression", "naive bayes", "lstm", "gru",
        "transformer", "bert", "word2vec", "fasttext", "glove",
        "information retrieval", "elasticsearch", "solr",
        "learning to rank", "bm25", "tf idf", "lda",
    }
    pre_llm_indicators = {_normalize(x) for x in pre_llm_indicators}
    has_pre_llm_ml = bool(skill_names_lower & pre_llm_indicators)
    deep_frameworks = {"pytorch", "tensorflow", "jax", "huggingface", "transformers"}
    deep_frameworks = {_normalize(x) for x in deep_frameworks}
    has_deep_frameworks = bool(skill_names_lower & deep_frameworks)
    return not has_pre_llm_ml and not has_deep_frameworks


# ----------------------------------------------------------------------------
# Experience band + tenure quality
# ----------------------------------------------------------------------------

def experience_band_score(yoe: float) -> float:
    """Sweet spot is 5-9 years. Inside band = 1.0, drop off outside."""
    if 5 <= yoe <= 9:
        return 1.0
    if 4 <= yoe < 5 or 9 < yoe <= 11:
        return 0.7
    if 3 <= yoe < 4 or 11 < yoe <= 13:
        return 0.4
    if yoe < 2 or yoe > 15:
        return 0.1
    return 0.5


def tenure_quality_score(c) -> float:
    """Longer average tenure at roles = better (less of a job-hopper).

    Title-chasers are penalized per JD.
    """
    career = c["career_history"]
    if not career:
        return 0.5
    avg = sum(ch["duration_months"] for ch in career) / len(career)
    # 24+ months avg = full
    if avg >= 30:
        return 1.0
    if avg >= 24:
        return 0.9
    if avg >= 18:
        return 0.6
    if avg >= 12:
        return 0.3
    return 0.1


# ----------------------------------------------------------------------------
# Education
# ----------------------------------------------------------------------------

def education_score(c) -> float:
    edu = c.get("education", []) or []
    if not edu:
        return 0.4
    tiers = [e.get("tier", "unknown") for e in edu]
    # tier_1 counts most
    if "tier_1" in tiers:
        return 1.0
    if "tier_2" in tiers:
        return 0.8
    if "tier_3" in tiers:
        return 0.6
    if "tier_4" in tiers:
        return 0.5
    return 0.4


# ----------------------------------------------------------------------------
# Location + external validation
# ----------------------------------------------------------------------------

def location_score(c) -> float:
    """Tier-1 Indian cities get full credit; relocating willingness boosts non-Tier-1.

    Per the JD: Pune/Noida are the JD-preferred locations (offices there);
    Hyderabad/Pune/Mumbai/Delhi NCR also welcome. Pune/Noida get a small
    boost over other Tier-1 cities.
    """
    p = c["profile"]
    loc = (p["location"] or "").lower()
    country = (p["country"] or "").lower()
    willing = c["redrob_signals"].get("willing_to_relocate", False)

    if country != "india":
        # Outside India: case-by-case per JD; only if willing to relocate to India
        if willing:
            return 0.5
        return 0.1
    # India
    # JD-preferred: Pune and Noida are the company's offices
    if "pune" in loc or "noida" in loc:
        return 1.0
    # Other Tier-1 Indian cities mentioned in JD
    is_tier1 = any(city in loc for city in TIER1_INDIAN_CITIES if city not in ("pune", "noida"))
    if is_tier1:
        return 0.92
    if willing:
        return 0.7
    return 0.4


def external_validation_score(c) -> float:
    sig = c["redrob_signals"]
    github = sig.get("github_activity_score", -1)
    # github = -1 means no GitHub linked; treat as neutral
    gh_component = 0.0
    if github >= 50:
        gh_component = 1.0
    elif github >= 25:
        gh_component = 0.7
    elif github >= 10:
        gh_component = 0.4
    elif github >= 0:
        gh_component = 0.2
    # else -1 -> 0.1 (no GitHub)
    # saved_by_recruiters = external interest signal
    saved = sig.get("saved_by_recruiters_30d", 0)
    saved_component = min(saved / 30.0, 1.0)
    return 0.7 * gh_component + 0.3 * saved_component


def salary_fit_score(c) -> float:
    """Returns 0..1 reflecting how well salary expectations match the role band.

    For a Series-A Senior AI Engineer in India, the realistic range is roughly
    20-55 LPA. We don't want to be too strict — the JD doesn't quote a number,
    but candidates with <15 LPA are usually mismatched (too junior or wrong
    domain), and >75 LPA are likely targeting FAANG-tier roles.
    """
    sal = c["redrob_signals"]["expected_salary_range_inr_lpa"]
    sal_max = sal.get("max", 0)
    sal_min = sal.get("min", 0)
    if sal_max <= 0 and sal_min <= 0:
        return 0.5  # unknown -> neutral
    mid = (sal_max + sal_min) / 2
    if 20 <= mid <= 55:
        return 1.0
    if 15 <= mid < 20 or 55 < mid <= 70:
        return 0.8
    if 10 <= mid < 15 or 70 < mid <= 85:
        return 0.5
    return 0.3


# ----------------------------------------------------------------------------
# Free-text evidence (summary + role descriptions)
# ----------------------------------------------------------------------------

def _candidate_freetext(c) -> str:
    """Concatenate the candidate's free-text fields into one lowercased blob.

    This is where the real signal (and the traps) live: a Tier-5 candidate may
    describe building a recommender in plain prose without listing buzzword
    skills, and a keyword-stuffer's prose reveals their actual (non-AI) job.
    """
    parts = []
    p = c.get("profile", {})
    parts.append(p.get("summary") or "")
    parts.append(p.get("headline") or "")
    for ch in c.get("career_history", []):
        parts.append(ch.get("description") or "")
    return " ".join(parts).lower()


def freetext_fit_score(c) -> float:
    """Score 0..1 from the free-text, independent of the skills list.

    Rewards prose evidence of building retrieval/ranking/recsys systems,
    thinking about ranking evaluation, and shipping to production at scale.
    Penalizes prose dominated by non-AI (marketing/sales/etc.) work.
    """
    blob = _candidate_freetext(c)
    if not blob:
        return 0.3  # nothing to go on -> mildly below neutral

    strong = sum(1 for ph in FREETEXT_STRONG_PHRASES if ph in blob)
    evalp = sum(1 for ph in FREETEXT_EVAL_PHRASES if ph in blob)
    prod = sum(1 for ph in FREETEXT_PRODUCT_PHRASES if ph in blob)
    stuffer = sum(1 for ph in FREETEXT_STUFFER_PHRASES if ph in blob)

    raw = (
        0.55 * min(strong, 4) / 4.0   # built retrieval/ranking/recsys
        + 0.25 * min(evalp, 2) / 2.0  # thinks about ranking evaluation
        + 0.20 * min(prod, 4) / 4.0   # shipped to production / at scale
    )
    # Stuffer prose is a strong tell that the AI skills are decoration.
    raw -= 0.30 * min(stuffer, 3) / 3.0
    return max(0.0, min(raw, 1.0))


# ----------------------------------------------------------------------------
# Availability multiplier
# ----------------------------------------------------------------------------

def availability_multiplier(c) -> float:
    """Returns 0..1.2 multiplier. Stacks positive signals, penalizes bad ones."""
    sig = c["redrob_signals"]
    score = 0.5  # neutral baseline

    # Open-to-work: strong positive
    if sig["open_to_work_flag"]:
        score += 0.15
    # Last active: more recent = better
    last_active = datetime.fromisoformat(sig["last_active_date"])
    days_inactive = (TODAY - last_active).days
    if days_inactive <= 30:
        score += 0.10
    elif days_inactive <= 60:
        score += 0.05
    elif days_inactive <= 90:
        score += 0.0
    elif days_inactive <= 180:
        score -= 0.10
    else:
        score -= 0.25  # 6+ months inactive per JD
    # Response rate
    rr = sig["recruiter_response_rate"]
    if rr >= 0.7:
        score += 0.10
    elif rr >= 0.4:
        score += 0.05
    elif rr >= 0.2:
        score -= 0.05
    else:
        score -= 0.20  # <20% = ghost
    # Notice period
    np_days = sig["notice_period_days"]
    if np_days <= 30:
        score += 0.10
    elif np_days <= 60:
        score += 0.05
    elif np_days <= 90:
        score += 0.0
    else:
        score -= 0.10
    # Interview completion rate
    ic = sig["interview_completion_rate"]
    if ic >= 0.8:
        score += 0.05
    elif ic < 0.5 and ic >= 0:
        score -= 0.10
    # GitHub activity
    gh = sig["github_activity_score"]
    if gh >= 25:
        score += 0.05
    # Saved by recruiters (proxy for being a desirable target)
    saved = sig["saved_by_recruiters_30d"]
    if saved >= 20:
        score += 0.05
    # Verified contact
    if sig["verified_email"] and sig["verified_phone"]:
        score += 0.03
    # LinkedIn
    if sig["linkedin_connected"]:
        score += 0.02

    return max(0.1, min(score, 1.2))


# ----------------------------------------------------------------------------
# Final composition
# ----------------------------------------------------------------------------

def compute_final_score(c) -> Tuple[float, dict]:
    """Returns (final_score, breakdown)."""
    p = c["profile"]
    yoe = p["years_of_experience"]

    # Hard disqualifiers first
    honeypot = compute_honeypot_score(c)
    if honeypot >= 0.5:
        return 0.0, {"honeypot": honeypot, "disqualified": True, "reason": "honeypot"}

    if is_pure_research(c):
        return 0.0, {"disqualified": True, "reason": "pure research"}
    if is_all_consulting(c):
        return 0.0, {"disqualified": True, "reason": "all-consulting career"}
    if is_cv_speech_robotics_only(c):
        return 0.0, {"disqualified": True, "reason": "CV/speech/robotics only"}

    # Sub-scores
    sk = skill_match_score(c)
    cr = career_fit_score(c)
    ft = freetext_fit_score(c)
    eb = experience_band_score(yoe)
    tq = tenure_quality_score(c)
    ed = education_score(c)
    lo = location_score(c)
    ev = external_validation_score(c)
    sf = salary_fit_score(c)
    lc_only_penalty = 0.7 if is_langchain_only(c) else 1.0

    # Weights sum to 1.0. Free-text (ft) is weighted meaningfully so that
    # plain-language Tier-5 candidates surface and keyword-stuffers sink,
    # rather than ranking purely on the skills list.
    jd_fit = (
        0.26 * sk
        + 0.24 * cr
        + 0.16 * ft
        + 0.09 * eb
        + 0.06 * tq
        + 0.04 * ed
        + 0.05 * lo
        + 0.06 * ev
        + 0.04 * sf
    ) * lc_only_penalty

    avail = availability_multiplier(c)
    final = jd_fit * avail

    breakdown = {
        "skill_match": sk,
        "career_fit": cr,
        "freetext_fit": ft,
        "experience_band": eb,
        "tenure_quality": tq,
        "education": ed,
        "location": lo,
        "external_validation": ev,
        "salary_fit": sf,
        "langchain_only_penalty": lc_only_penalty,
        "availability": avail,
        "jd_fit": jd_fit,
        "honeypot": honeypot,
        "disqualified": False,
    }
    return final, breakdown


# ----------------------------------------------------------------------------
# Reasoning
# ----------------------------------------------------------------------------

def make_reasoning(c, final: float, breakdown: dict) -> str:
    """Generate a 1-2 sentence, profile-specific reasoning.

    Constraint: don't mention skills/companies/years that aren't in the profile.
    """
    p = c["profile"]
    title = p["current_title"]
    company = p["current_company"]
    yoe = p["years_of_experience"]
    skills = c["skills"]
    career = c["career_history"]
    sig = c["redrob_signals"]

    # Pick the 2-3 strongest JD-aligned skills actually present in the profile
    skill_names = [s["name"] for s in skills]
    must_have_hits = []
    for group_kws in [MUST_HAVE_KEYWORDS, STRONG_KEYWORDS]:
        for kws in group_kws.values():
            for name in skill_names:
                lname = name.lower()
                for kw in kws:
                    if (len(kw) > 4 or not kw.isalpha()) and kw in lname:
                        if name not in must_have_hits:
                            must_have_hits.append(name)
                        break
                    if (len(kw) <= 4 and kw.isalpha()) and f" {kw} " in f" {lname} ":
                        if name not in must_have_hits:
                            must_have_hits.append(name)
                        break
    must_have_hits = must_have_hits[:3]

    # Industry / product-company summary.
    # Exclude the current company so we don't list it under "prior" experience.
    product_roles = [ch for ch in career if _company_is_product_like(ch["industry"], ch["company_size"])]
    product_companies = sorted(
        {ch["company"] for ch in product_roles if ch["company"] and ch["company"] != company}
    )

    # Location summary
    loc = p["location"]
    country = p["country"]
    willing = sig["willing_to_relocate"]

    # Build the sentence
    parts = []

    # Sentence 1: career/title summary
    s1 = f"{title} with {yoe:.1f} years"
    if company:
        s1 += f" currently at {company}"
    if product_companies:
        s1 += f"; prior product-company experience at {', '.join(product_companies[:2])}"
    s1 += "."
    parts.append(s1)

    # Sentence 2: skill match + concerns.
    # Prefer listed skills; fall back to free-text evidence so plain-language
    # Tier-5 candidates aren't described as having nothing.
    blob = _candidate_freetext(c)
    ft_hit = next((ph for ph in FREETEXT_STRONG_PHRASES if ph in blob), None)
    if must_have_hits:
        s2 = f"Profile shows direct JD-aligned skills in {', '.join(must_have_hits[:3])}"
    elif ft_hit:
        s2 = f"Few buzzword skills listed, but career history describes hands-on {ft_hit} work"
    else:
        s2 = "Limited explicit JD-aligned skills listed"
    # Concern: notice / last active / response rate
    concerns = []
    np_days = sig["notice_period_days"]
    if np_days > 60:
        concerns.append(f"{np_days}-day notice period")
    if not sig["open_to_work_flag"]:
        concerns.append("not flagged open-to-work")
    last_active = datetime.fromisoformat(sig["last_active_date"])
    days_inactive = (TODAY - last_active).days
    if days_inactive > 120:
        concerns.append(f"inactive {days_inactive} days")
    rr = sig["recruiter_response_rate"]
    if rr < 0.3:
        concerns.append(f"low recruiter response rate ({rr:.0%})")
    if breakdown.get("langchain_only_penalty", 1.0) < 1.0:
        concerns.append("LangChain-heavy without deeper ML")
    if breakdown.get("experience_band", 1.0) < 0.6:
        if yoe < 5:
            concerns.append(f"below 5-yr target band ({yoe:.1f} yrs)")
        else:
            concerns.append(f"above target band ({yoe:.1f} yrs)")
    if concerns:
        s2 += f"; concerns: {', '.join(concerns[:2])}"
    s2 += "."
    parts.append(s2)

    # Cap at 2 sentences / ~330 chars
    text = " ".join(parts)
    if len(text) > 350:
        text = text[:347].rstrip(",.; ") + "..."
    return text