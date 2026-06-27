"""
JD-aligned taxonomy for the Senior AI Engineer — Founding Team role at Redrob AI.

Source: job_description.docx
The role requires (in priority order):
1. Production embeddings-based retrieval systems (sentence-transformers, BGE, E5, OpenAI embeddings, etc.)
2. Vector databases / hybrid search (Pinecone, Weaviate, Qdrant, Milvus, FAISS, OpenSearch, Elasticsearch)
3. Strong Python
4. Evaluation frameworks for ranking (NDCG, MRR, MAP, A/B tests)

Nice-to-haves:
- LLM fine-tuning (LoRA, QLoRA, PEFT)
- Learning-to-rank (XGBoost, neural)
- HR-tech/recruiting tech/marketplace products
- Distributed systems / large-scale inference
- Open-source contributions

Explicitly disqualified:
- Pure research (no production)
- Recent (under 12 months) AI experience built only on LangChain + OpenAI API
- Senior engineers who haven't written code in 18 months
- Career title-chasers (Senior -> Staff -> Principal by job-hopping every 1.5y)
- All-consulting (TCS, Infosys, Wipro, Accenture, Cognizant, Capgemini) — unless prior product-company experience
- CV / speech / robotics without NLP/IR
- 5+ years closed-source proprietary systems without external validation
"""

# Tier 1 (must-have for senior AI engineer at Redrob)
MUST_HAVE_KEYWORDS = {
    # Core ML / retrieval / ranking skill set
    "embeddings": [
        "embedding", "embeddings", "sentence-transformers", "sentence_transformers",
        "bge", "e5", "openai embeddings", "word2vec", "bert", "sentence embedding",
        "vector search", "semantic search",
    ],
    "retrieval": [
        "retrieval", "retrieval-augmented", "rag", "hybrid search", "dense retrieval",
        "information retrieval", "ir", "reranking", "re-ranking", "reranker",
        "cross-encoder", "bm25", "lexical search",
    ],
    "vector_db": [
        "pinecone", "weaviate", "qdrant", "milvus", "faiss", "annoy", "opensearch",
        "elasticsearch", "vespa", "vald",
    ],
    "python": ["python"],
    "evaluation": [
        "ndcg", "mrr", "map", "learning to rank", "learning-to-rank", "lambdarank",
        "xgboost rank", "ranknet", "lambdarank", "evaluation framework",
    ],
}

# Tier 2 (strong signal of being the right kind of engineer)
STRONG_KEYWORDS = {
    "llm_stack": [
        "llm", "large language model", "transformer", "gpt", "claude",
        "prompt engineering", "fine-tuning", "fine tuning", "lora", "qlora", "peft",
        "instruction tuning", "rlhf", "dpo", "distillation",
    ],
    "agentic_systems": [
        "langchain", "llamaindex", "haystack", "agent", "agents", "tool use",
        "function calling", "agentic", "workflow orchestration",
    ],
    "applied_ml_frameworks": [
        "pytorch", "tensorflow", "jax", "transformers", "huggingface", "scikit-learn",
        "sklearn", "xgboost", "lightgbm", "catboost",
    ],
    "mlops": [
        "mlops", "mlflow", "kubeflow", "wandb", "weights & biases", "bentoml",
        "model deployment", "model serving", "feature store", "feature engineering",
    ],
    "recsys_search": [
        "recommendation", "recommender", "search system", "ranking system", "match",
        "candidate matching", "candidate ranking", "talent intelligence",
    ],
}

# Tier 3 (nice-to-have but supporting signals)
SUPPORTIVE_KEYWORDS = {
    "data_eng": [
        "spark", "kafka", "airflow", "dbt", "snowflake", "bigquery", "databricks",
        "data pipeline", "data pipelines", "etl", "elt", "data warehouse",
    ],
    "infra": [
        "kubernetes", "k8s", "docker", "aws", "gcp", "azure", "terraform",
        "distributed systems", "scalability", "load balancing",
    ],
    "opensource": [
        "open source", "open-source", "github", "contributor",
    ],
    "domain_hrtech": [
        "hr-tech", "hr tech", "recruiting", "recruitment", "talent", "applicant tracking",
        "ats", "marketplace",
    ],
}

# Keywords that suggest the candidate is NOT a fit for this specific role
NEGATIVE_KEYWORDS = {
    "pure_research_markers": [
        "academic", "phd", "postdoc", "research scientist", "research only",
        "lab researcher", "thesis",
    ],
    "framework_only_markers": [
        # LangChain-only without deeper ML is a disqualifier per the JD.
        # We'll check this carefully in the scorer: only penalize if the
        # candidate ONLY has LangChain + OpenAI API stuff and nothing deeper.
    ],
    "cv_speech_robotics_only": [
        "object detection", "image classification", "segmentation", "yolo",
        "autonomous driving", "robotics", "self-driving", "computer vision",
        "speech recognition", "tts", "text-to-speech", "asr",
        "open cv", "opencv",
    ],
    "frontend_keywords": [
        "react", "vue.js", "angular", "css", "html", "tailwind", "figma",
        "ui/ux", "ux design", "photoshop",
    ],
    "non_eng_keywords": [
        "marketing", "seo", "content writing", "sales", "accounting",
        "tally", "excel", "tally", "human resources", "recruitment coordination",
        "talent acquisition", "project management", "scrum master", "agile coach",
    ],
}

# Companies/industries that are explicitly flagged in the JD
CONSULTING_COMPANIES = {
    "tcs", "infosys", "wipro", "accenture", "cognizant", "capgemini",
    "hcl", "tech mahindra", "ltimindtree", "mindtree",
    "persistent", "mphasis", "larsen & toubro infotech", "lti",
}

# Industries that count as "product" companies for the JD (not pure consulting/services)
PRODUCT_INDUSTRIES = {
    "ai/ml", "conversational ai", "voice ai", "edtech", "fintech", "saas",
    "e-commerce", "food delivery", "transportation", "adtech",
    "insurance tech", "social media", "gaming", "healthtech",
    "cybersecurity", "data analytics", "cloud infrastructure",
}

# Tier-1 Indian cities per the JD
TIER1_INDIAN_CITIES = {
    "bangalore", "bengaluru", "hyderabad", "pune", "mumbai", "delhi", "noida",
    "gurgaon", "gurugram", "chennai", "kolkata",
}

# Specific keywords that are common in non-AI roles and would be keyword-stuffing
KEYWORD_STUFFING_RED_FLAGS = [
    # These are typical trap skills that non-AI candidates list alongside their main domain
    "pinecone", "weaviate", "qdrant", "milvus", "faiss",
]

# ---------------------------------------------------------------------------
# Free-text evidence phrases.
#
# The JD is explicit that the right answer is NOT "most AI keywords in the
# skills list". A Tier-5 candidate may describe building a recommendation or
# search system in plain language in their summary / role descriptions without
# ever listing "RAG" or "Pinecone" as a skill. These phrases are matched
# against the free-text `summary` and per-role `description` fields to recover
# that signal — and to catch keyword-stuffers whose prose reveals a non-AI job.
# ---------------------------------------------------------------------------

# Strong evidence of having actually built retrieval / ranking / recsys systems
# at production scale. Phrase-level (multi-word) to avoid keyword-stuffing noise.
FREETEXT_STRONG_PHRASES = [
    "recommendation system", "recommender system", "recommendation engine",
    "recommender", "recommendation",
    "search ranking", "ranking system", "ranking model", "ranking pipeline",
    "learning to rank", "learning-to-rank",
    "semantic search", "vector search", "nearest neighbor", "nearest-neighbor",
    "information retrieval", "retrieval system", "retrieval pipeline",
    "dense retrieval", "hybrid search", "hybrid retrieval", "re-ranking",
    "reranking", "candidate matching", "candidate ranking", "matching system",
    "personalization", "personalisation", "relevance tuning", "relevance ranking",
    "embedding", "embeddings", "sentence transformer", "two-tower",
    "retrieval augmented", "retrieval-augmented",
]

# Evidence the candidate has thought about ranking *evaluation* — the JD calls
# this out as a must-have ("NDCG, MRR, MAP, offline-to-online correlation").
FREETEXT_EVAL_PHRASES = [
    "ndcg", "mrr", "mean reciprocal rank", "mean average precision",
    "offline evaluation", "online evaluation", "a/b test", "ab test",
    "ab testing", "a/b testing", "click-through rate", "click through rate",
    "engagement metric", "recall@", "precision@", "offline-to-online",
]

# Evidence of shipping to real users at a product company (vs. pure research /
# slideware). Helps rank the "scrappy product-engineer" the JD wants.
FREETEXT_PRODUCT_PHRASES = [
    "production", "in production", "deployed to", "shipped", "real users",
    "at scale", "serving", "latency", "throughput", "millions of",
    "live traffic", "rolled out", "launched",
]

# Prose markers of a non-AI job (keyword-stuffer tell). If the free-text is
# dominated by these and the title is non-engineering, the AI skills are noise.
FREETEXT_STUFFER_PHRASES = [
    "marketing campaign", "marketing campaigns", "seo", "social media",
    "brand", "content calendar", "content writing", "copywriting",
    "sales target", "sales pipeline", "lead generation", "quota",
    "bookkeeping", "accounts payable", "accounts receivable", "payroll",
    "recruitment drive", "talent acquisition", "onboarding employees",
    "graphic design", "photoshop", "illustrator", "wireframe",
    "customer support tickets", "stakeholder management", "project timelines",
]