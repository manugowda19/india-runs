"""Look at 'AI Engineer'-title candidates and python-skilled candidates to understand the real signal."""
import json
from collections import Counter
from datetime import datetime

PATH = "/Users/manu/Downloads/[PUB] India_runs_data_and_ai_challenge/India_runs_data_and_ai_challenge/candidates.jsonl"

ai_titles = []
ai_industry = []
specific_skill_names = Counter()
consulting_companies = {"tcs", "infosys", "wipro", "accenture", "cognizant", "capgemini", "hcl", "tech mahindra", "ltimindtree", "mindtree"}
realistic_skill_examples = []
TODAY = datetime(2026, 6, 20)
n = 0

with open(PATH) as f:
    for line in f:
        c = json.loads(line)
        p = c["profile"]
        title = p["current_title"].lower()
        skills_lower = [s["name"].lower() for s in c["skills"]]
        if any(k in title for k in ["ai engineer", "ml engineer", "machine learning", "data scientist", "nlp", "applied ml", "research engineer"]):
            ai_titles.append(c)
        if "python" in skills_lower:
            realistic_skill_examples.append(c)
        n += 1

print(f"Total: {n}, AI/ML/D.Scientist/NLP titled: {len(ai_titles)}, with python skill: {len(realistic_skill_examples)}")
print()

# Show 5 AI Engineers
print("=== AI Engineer examples ===")
for c in ai_titles[:5]:
    p = c["profile"]
    print(f"\n{c['candidate_id']}: {p['current_title']} at {p['current_company']} ({p['current_industry']}, {p['current_company_size']})")
    print(f"  YoE: {p['years_of_experience']}, Location: {p['location']}, {p['country']}")
    print(f"  Headline: {p['headline']}")
    print(f"  Summary: {p['summary'][:200]}")
    print(f"  Career history ({len(c['career_history'])}):")
    for ch in c['career_history'][:3]:
        print(f"    - {ch['title']} @ {ch['company']} ({ch['industry']}, {ch['company_size']}) dur={ch['duration_months']}m")
    print(f"  Skills ({len(c['skills'])}):")
    for s in c['skills'][:8]:
        print(f"    - {s['name']} ({s['proficiency']}, {s.get('duration_months',0)}m)")
    sig = c['redrob_signals']
    print(f"  Signals: open={sig['open_to_work_flag']}, last_active={sig['last_active_date']}, rr={sig['recruiter_response_rate']}, notice={sig['notice_period_days']}d, github={sig['github_activity_score']}, saved_30d={sig['saved_by_recruiters_30d']}, expected_salary={sig['expected_salary_range_inr_lpa']}")
