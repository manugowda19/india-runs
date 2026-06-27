"""Quick exploratory analysis on the candidates pool to understand distributions."""
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime

PATH = "/Users/manu/Downloads/[PUB] India_runs_data_and_ai_challenge/India_runs_data_and_ai_challenge/candidates.jsonl"

# Load all (we have enough RAM; it's ~1.5 GB parsed)
print("Loading...", flush=True)
candidates = []
with open(PATH, "r") as f:
    for line in f:
        candidates.append(json.loads(line))
print(f"Loaded {len(candidates)} candidates", flush=True)

# Distributions
title_counter = Counter()
industry_counter = Counter()
country_counter = Counter()
skill_counter = Counter()
yoe_buckets = Counter()
consulting_companies = {"tcs", "infosys", "wipro", "accenture", "cognizant", "capgemini", "hcl", "tech mahindra", "ltimindtree", "mindtree"}
ai_skill_keywords = [
    "embedding", "retrieval", "rag", "vector", "pinecone", "weaviate", "qdrant", "milvus",
    "faiss", "elasticsearch", "opensearch",
    "lstm", "transformer", "llm", "gpt", "bert", "fine-tun", "lora", "qlora", "peft",
    "sentence-transformers", "bge", "e5", "sentence_transformers",
    "learning to rank", "lambdarank", "xgboost rank", "neural ranker",
    "ndcg", "mrr", "map", "evaluation",
    "nlp", "natural language", "information retrieval",
    "recommendation system", "search system", "ranking system",
    "python",
]
keyword_counter = Counter()
has_python = 0
has_ai_skill = 0
has_consulting_only = 0
ai_keywords_by_candidate = []
career_industries_per_candidate = []
open_to_work = 0
last_active_recent = 0  # last 60 days
TODAY = datetime(2026, 6, 20)

for c in candidates:
    p = c["profile"]
    title_counter[p["current_title"]] += 1
    industry_counter[p["current_industry"]] += 1
    country_counter[p["country"]] += 1

    yoe = p["years_of_experience"]
    if yoe < 2: yoe_buckets["<2"] += 1
    elif yoe < 5: yoe_buckets["2-5"] += 1
    elif yoe < 9: yoe_buckets["5-9"] += 1
    else: yoe_buckets["9+"] += 1

    # Skill signals
    skill_names = [s["name"].lower() for s in c["skills"]]
    matched = 0
    for kw in ai_skill_keywords:
        for sn in skill_names:
            if kw in sn:
                matched += 1
                break
    ai_keywords_by_candidate.append(matched)
    if any("python" in sn for sn in skill_names):
        has_python += 1
    if matched >= 2:
        has_ai_skill += 1

    # Career history industries
    inds = set()
    for ch in c["career_history"]:
        inds.add(ch["industry"].lower())
    career_industries_per_candidate.append(inds)

    # Consulting-only?
    companies_lower = [ch["company"].lower() for ch in c["career_history"]] + [p["current_company"].lower()]
    if all(any(cn in co for cn in consulting_companies) for co in companies_lower if co):
        has_consulting_only += 1

    # signals
    sig = c["redrob_signals"]
    if sig["open_to_work_flag"]:
        open_to_work += 1
    last_active = datetime.fromisoformat(sig["last_active_date"])
    if (TODAY - last_active).days <= 60:
        last_active_recent += 1

print(f"\n=== Top current titles ===")
for t, n in title_counter.most_common(20):
    print(f"  {n:6}  {t}")
print(f"\n=== Top industries ===")
for t, n in industry_counter.most_common(15):
    print(f"  {n:6}  {t}")
print(f"\n=== Top countries ===")
for t, n in country_counter.most_common(15):
    print(f"  {n:6}  {t}")
print(f"\n=== YoE buckets ===")
for t, n in yoe_buckets.most_common():
    print(f"  {t}: {n}")
print(f"\n=== AI-skill keyword matches ===")
print(f"  with python: {has_python}")
print(f"  with >=2 AI keywords in skills: {has_ai_skill}")
print(f"  consulting-only career: {has_consulting_only}")
print(f"  open_to_work=True: {open_to_work}")
print(f"  last_active <=60d: {last_active_recent}")
print(f"  avg AI keyword hits: {sum(ai_keywords_by_candidate)/len(ai_keywords_by_candidate):.2f}")
print(f"  max AI keyword hits: {max(ai_keywords_by_candidate)}")

# Top skills overall
for s in c["skills"]:
    skill_counter[s["name"]] += 1
print(f"\n=== Top 30 skills ===")
for t, n in skill_counter.most_common(30):
    print(f"  {n:6}  {t}")
