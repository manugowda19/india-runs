"""Look for traps (HR/Marketing w/ AI skills) and honeypots."""
import json
from datetime import datetime

PATH = "/Users/manu/Downloads/[PUB] India_runs_data_and_ai_challenge/India_runs_data_and_ai_challenge/candidates.jsonl"

consulting_companies = {"tcs", "infosys", "wipro", "accenture", "cognizant", "capgemini", "hcl", "tech mahindra", "ltimindtree", "mindtree"}
TODAY = datetime(2026, 6, 20)

# Sample candidates across many profiles
samples_by_kind = {
    "HR with AI skills": [],
    "Marketing with AI skills": [],
    "Civil with AI skills": [],
    "Accountant with AI skills": [],
    "Graphic Designer with AI skills": [],
    "Customer Support with AI skills": [],
    "All-consulting AI candidate": [],
    "AI Engineer (real)": [],
    "Software Engineer with AI": [],
    "Data Scientist (real)": [],
    "Backend Engineer with python": [],
    "Cloud Engineer with AI": [],
}

# Honeypot suspects
honeypots = []

with open(PATH) as f:
    for line in f:
        c = json.loads(line)
        p = c["profile"]
        title = p["current_title"].lower()
        skills_lower = [s["name"].lower() for s in c["skills"]]
        has_ai = any(k in s for s in skills_lower for k in ["rag", "embedding", "faiss", "pinecone", "qdrant", "milvus", "llm", "fine-tun", "lora", "qlora", "learning to rank", "sentence transformer", "vector"])
        companies = [ch["company"].lower() for ch in c["career_history"]] + [p["current_company"].lower()]
        is_all_consulting = companies and all(any(cn in co for cn in consulting_companies) for co in companies if co)
        
        kind = None
        if "hr" in title: kind = "HR with AI skills"
        elif "marketing" in title: kind = "Marketing with AI skills"
        elif "civil" in title: kind = "Civil with AI skills"
        elif "accountant" in title: kind = "Accountant with AI skills"
        elif "graphic" in title: kind = "Graphic Designer with AI skills"
        elif "customer support" in title: kind = "Customer Support with AI skills"
        elif "ai engineer" in title or "ai research engineer" in title: kind = "AI Engineer (real)"
        elif "data scientist" in title or "ml engineer" in title or "machine learning" in title: kind = "Data Scientist (real)"
        elif "software engineer" in title: kind = "Software Engineer with AI"
        elif "backend" in title: kind = "Backend Engineer with python"
        elif "cloud" in title: kind = "Cloud Engineer with AI"
        
        if kind and has_ai and len(samples_by_kind[kind]) < 2:
            samples_by_kind[kind].append(c)
        if is_all_consulting and has_ai and len(samples_by_kind["All-consulting AI candidate"]) < 2:
            samples_by_kind["All-consulting AI candidate"].append(c)
        
        # Honeypot detection: pick candidates where total career_months >> years_of_experience*12
        # OR where skills include 10+ "expert" with 0 months
        # OR where company_size / title doesn't fit industry
        # OR company "founded" date contradicts career start
        
        # Check for impossible skill profile
        expert_skills_zero_months = sum(1 for s in c["skills"] if s["proficiency"] == "expert" and s.get("duration_months", 0) == 0)
        expert_skills_short_months = sum(1 for s in c["skills"] if s["proficiency"] == "expert" and s.get("duration_months", 0) < 6)
        total_expert = sum(1 for s in c["skills"] if s["proficiency"] == "expert")
        
        # Career timeline consistency
        sum_durations = sum(ch["duration_months"] for ch in c["career_history"])
        declared_yoe = p["years_of_experience"]
        # Overlap detection: any two careers where their date ranges overlap?
        from itertools import combinations
        overlaps = 0
        for a, b in combinations(c["career_history"], 2):
            a_start = a["start_date"]; a_end = a["end_date"] or "9999-12-31"
            b_start = b["start_date"]; b_end = b["end_date"] or "9999-12-31"
            if max(a_start, b_start) < min(a_end, b_end):
                overlaps += 1
        
        # Suspicious: declared yoe differs a lot from sum of durations
        # 5+ expert skills with 0-3 months each is suspicious
        if total_expert >= 5 and expert_skills_zero_months >= 3:
            honeypots.append(("many_expert_zero_months", c))
        if overlaps >= 2:
            honeypots.append(("multiple_overlaps", c))
        if declared_yoe < 3 and total_expert >= 4 and expert_skills_short_months >= 3:
            honeypots.append(("junior_with_many_expert", c))

print("=== Per-kind samples (with AI keywords) ===")
for kind, cs in samples_by_kind.items():
    if not cs:
        continue
    print(f"\n--- {kind} (showing {len(cs)}) ---")
    for c in cs[:1]:
        p = c["profile"]
        print(f"  {c['candidate_id']}: {p['current_title']} @ {p['current_company']} ({p['current_industry']}, {p['current_company_size']})")
        print(f"    YoE: {p['years_of_experience']}, Location: {p['location']}")
        skills_str = ", ".join(f"{s['name']}({s['proficiency']},{s.get('duration_months',0)}m)" for s in c['skills'][:8])
        print(f"    Skills: {skills_str}")
        sig = c['redrob_signals']
        print(f"    Signals: open={sig['open_to_work_flag']}, last_active={sig['last_active_date']}, rr={sig['recruiter_response_rate']}, notice={sig['notice_period_days']}d, github={sig['github_activity_score']}")
        print(f"    Career: {len(c['career_history'])} roles; industries: {[ch['industry'] for ch in c['career_history']]}")

print(f"\n=== Honeypot candidates (sampled) ===")
from collections import Counter
honeypot_kinds = Counter(r[0] for r in honeypots)
print(f"Honeypot counts: {honeypot_kinds}")
print(f"Total suspicious: {len(honeypots)}, unique IDs: {len(set(c['candidate_id'] for _, c in honeypots))}")

# Show some examples
shown_kinds = set()
for kind, c in honeypots:
    if kind in shown_kinds: continue
    shown_kinds.add(kind)
    p = c["profile"]
    print(f"\n--- {kind} ---")
    print(f"  {c['candidate_id']}: {p['current_title']} @ {p['current_company']} ({p['current_industry']}, {p['current_company_size']})")
    print(f"    YoE: {p['years_of_experience']}, Location: {p['location']}")
    print(f"    Headline: {p['headline']}")
    print(f"    Summary: {p['summary'][:200]}")
    skills_str = ", ".join(f"{s['name']}({s['proficiency']},{s.get('duration_months',0)}m)" for s in c['skills'])
    print(f"    Skills: {skills_str}")
    print(f"    Career: {len(c['career_history'])} roles:")
    for ch in c['career_history']:
        print(f"      - {ch['title']} @ {ch['company']} ({ch['industry']}) {ch['start_date']} -> {ch['end_date']} dur={ch['duration_months']}m")
