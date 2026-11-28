"""Sample pack: one fictional role, six fictional CVs, a gold rubric and expected outcomes.

Used for (1) the one-click "Load sample role" demo and (2) the evaluation suite. All people and
companies are invented. Facts are hand-labelled so loading the sample is instant and the eval
measures scoring quality only.
"""
from __future__ import annotations

SAMPLE_JOB = {
    "title": "AI Solutions Engineer",
    "department": "Applied AI",
    "location": "Remote (PKT ± 4h)",
    "description": """Northwind Labs builds AI agents for mid-market operations teams. As an AI Solutions Engineer you
will turn customer workflows into reliable, production-grade agents.

What you'll do
- Design and ship LangGraph / Deep Agent harnesses with custom tools, memory and human-in-the-loop steps.
- Build the product surface: Next.js + Tailwind front ends backed by Supabase/Postgres.
- Own reliability: evaluation sets, tracing, fallbacks, latency and cost budgets.
- Work directly with customers to scope problems, run demos and translate needs into technical designs.

Must have
- 2+ years shipping production software in Python and TypeScript.
- Hands-on experience building LLM applications (RAG, tool calling or agents) used by real users.
- Full-stack delivery: React/Next.js, APIs, Postgres, deployment.

Nice to have
- LangGraph / LangChain in production, pgvector or another vector store, evals in CI.
- Customer-facing or pre-sales experience.

Notice period of 8 weeks or less.""",
    "knockouts": {"min_years": 2, "required_skills": ["python", "typescript"], "max_notice_weeks": 8},
}

GOLD_RUBRIC = [
    {"id": "llm_apps_production", "name": "LLM apps in production", "kind": "must", "weight": 5,
     "description": "Built RAG, tool-calling or agent systems used by real users.",
     "signals": ["shipped an agent/RAG feature to users", "names a framework (LangGraph, LangChain)", "usage numbers"]},
    {"id": "fullstack_delivery", "name": "Full-stack delivery", "kind": "must", "weight": 4,
     "description": "Owns features end-to-end across Next.js/React, APIs and Postgres.",
     "signals": ["Next.js/React in production", "API + database design", "deployed and operated it"]},
    {"id": "python_typescript", "name": "Python and TypeScript depth", "kind": "must", "weight": 4,
     "description": "Professional use of both Python and TypeScript.",
     "signals": ["Python services", "TypeScript front ends or Node APIs"]},
    {"id": "reliability_evals", "name": "Reliability and evaluation", "kind": "must", "weight": 3,
     "description": "Evals, tracing, fallbacks, tests, latency/cost budgets.",
     "signals": ["eval sets / golden data", "monitoring or tracing", "measured improvement"]},
    {"id": "customer_facing", "name": "Customer-facing problem solving", "kind": "nice", "weight": 3,
     "description": "Scoping, demos and translating customer needs into designs.",
     "signals": ["worked with clients", "pre-sales demos", "discovery workshops"]},
    {"id": "vector_search", "name": "Vector search and retrieval", "kind": "nice", "weight": 2,
     "description": "Embeddings, pgvector or similar, hybrid search.",
     "signals": ["pgvector/Pinecone", "chunking strategy", "hybrid retrieval"]},
    {"id": "unsupported_claims", "name": "Unsupported skill claims", "kind": "red_flag", "weight": 2,
     "description": "Long skill lists or senior titles with no supporting experience.",
     "signals": ["skills never used in any role", "senior title with very short tenure"]},
]

SAMPLE_CVS = [
    {
        "key": "ayesha", "file_name": "Ayesha_Rahman_CV.pdf",
        "expected": {"min": 75, "max": 100, "bands": ["strong_yes", "yes"], "knockout": True},
        "facts": {"full_name": "Ayesha Rahman", "email": "ayesha.rahman@example.com", "location": "Lahore, Pakistan",
                  "years_experience": 4.5, "current_title": "Senior AI Engineer", "work_authorization": ["Pakistan"],
                  "needs_sponsorship": False, "notice_period_weeks": 4,
                  "skills": ["python", "typescript", "langgraph", "langchain", "next.js", "supabase", "postgres",
                             "pgvector", "fastapi", "langsmith"],
                  "education": ["BSc Computer Science, LUMS (2020)"], "languages": ["English", "Urdu"],
                  "timeline": [{"title": "Senior AI Engineer", "company": "Ledgerline", "start": "2023-03", "end": "present", "employment_type": "full_time"},
                               {"title": "Software Engineer", "company": "Cartwheel Commerce", "start": "2020-08", "end": "2023-02", "employment_type": "full_time"}]},
        "text": """Ayesha Rahman
Lahore, Pakistan · ayesha.rahman@example.com · +92 300 0000000 · github.com/ayesha-builds

SUMMARY
AI engineer who ships agents customers actually use. 4.5 years building Python and TypeScript products,
the last 2.5 years leading LLM features end to end.

EXPERIENCE
Senior AI Engineer — Ledgerline (fintech SaaS), Mar 2023 – Present
- Designed and shipped a LangGraph invoice-reconciliation agent with 6 custom tools and a human approval
  step; used by 140 finance teams, cutting month-end close time by 38%.
- Built the evaluation harness: 420-case golden set run in GitHub Actions on every prompt change; caught
  3 regressions before release. Added LangSmith tracing and a model fallback that reduced failed runs from 4.1% to 0.6%.
- Built retrieval over 2M documents with Supabase pgvector and hybrid keyword search; p95 latency 900 ms.
- Ran weekly discovery calls with design-partner customers and turned them into technical specs.

Software Engineer — Cartwheel Commerce, Aug 2020 – Feb 2023
- Built Next.js + TypeScript storefront features and FastAPI services on Postgres for 30k merchants.
- Owned the order-export pipeline end to end, from schema design to on-call.

SKILLS
Python, TypeScript, LangGraph, LangChain, Next.js, React, Tailwind, Supabase, Postgres, pgvector, FastAPI, LangSmith, Docker, AWS

EDUCATION
BSc Computer Science, LUMS (2020)

Notice period: 4 weeks. Authorised to work in Pakistan.""",
    },
    {
        "key": "daniel", "file_name": "Daniel_Okafor_CV.docx",
        "expected": {"min": 50, "max": 80, "bands": ["yes", "maybe"], "knockout": True},
        "facts": {"full_name": "Daniel Okafor", "email": "daniel.okafor@example.com", "location": "Lagos, Nigeria (remote)",
                  "years_experience": 5, "current_title": "Full-Stack Engineer", "work_authorization": ["Nigeria"],
                  "needs_sponsorship": False, "notice_period_weeks": 4,
                  "skills": ["typescript", "python", "next.js", "react", "node.js", "postgres", "prisma", "openai api"],
                  "education": ["BEng Electrical Engineering, University of Lagos (2019)"], "languages": ["English"],
                  "timeline": [{"title": "Full-Stack Engineer", "company": "Brightpath Agency", "start": "2021-01", "end": "present", "employment_type": "full_time"},
                               {"title": "Junior Developer", "company": "Kola Systems", "start": "2019-09", "end": "2020-12", "employment_type": "full_time"}]},
        "text": """Daniel Okafor
Lagos, Nigeria (remote) · daniel.okafor@example.com

PROFILE
Full-stack engineer with 5 years of TypeScript and Python experience, mostly building client projects at a
digital agency. Recently started building LLM features.

EXPERIENCE
Full-Stack Engineer — Brightpath Agency, Jan 2021 – Present
- Led delivery of 12 client web apps in Next.js, Node.js and Postgres (Prisma); acted as technical lead in
  client workshops and sales demos.
- Built a support-ticket summariser using the OpenAI API for one retail client (internal pilot, 25 agents).
- Wrote Python data-import scripts and a small FastAPI service for a logistics client.
- Introduced Playwright end-to-end tests and CI pipelines on GitHub Actions for agency projects.

Junior Developer — Kola Systems, Sep 2019 – Dec 2020
- Built React dashboards and REST APIs.

PROJECTS
- Side project: RAG chatbot over my notes using LangChain and Chroma (personal use).

SKILLS
TypeScript, JavaScript, Python, Next.js, React, Node.js, Postgres, Prisma, OpenAI API, Playwright, Docker

EDUCATION
BEng Electrical Engineering, University of Lagos (2019)

Available with 4 weeks' notice.""",
    },
    {
        "key": "mei", "file_name": "Mei_Lin_Chen_CV.pdf",
        "expected": {"min": 0, "max": 45, "bands": ["no", "maybe"], "knockout": False},
        "facts": {"full_name": "Mei Lin Chen", "email": "meilin.chen@example.com", "location": "Kuala Lumpur, Malaysia",
                  "years_experience": 1.5, "current_title": "Head of AI", "work_authorization": ["Malaysia"],
                  "needs_sponsorship": False, "notice_period_weeks": 2,
                  "skills": ["langgraph", "langchain", "crewai", "autogen", "python", "typescript", "kubernetes",
                             "rust", "go", "pytorch", "tensorflow", "next.js", "supabase", "aws", "gcp", "azure"],
                  "education": ["Diploma in Marketing (2021)", "12-week AI bootcamp (2023)"], "languages": ["English", "Mandarin", "Malay"],
                  "timeline": [{"title": "Head of AI", "company": "PromptPeak (2-person startup)", "start": "2024-04", "end": "present", "employment_type": "full_time"},
                               {"title": "Marketing Analyst", "company": "Sunrise Retail", "start": "2023-01", "end": "2024-03", "employment_type": "full_time"}]},
        "text": """Mei Lin Chen
Kuala Lumpur, Malaysia · meilin.chen@example.com

SUMMARY
Visionary, results-driven AI leader and world-class agentic systems expert passionate about leveraging
cutting-edge synergies to revolutionise the future of work.

EXPERIENCE
Head of AI — PromptPeak (2-person startup), Apr 2024 – Present
- Spearheaded the AI vision and strategy.
- Leveraged LangGraph, CrewAI and AutoGen to drive innovation.

Marketing Analyst — Sunrise Retail, Jan 2023 – Mar 2024
- Built weekly campaign reports in Excel and Google Data Studio.
- Wrote social media copy with ChatGPT.

SKILLS
LangGraph, LangChain, CrewAI, AutoGen, Python, TypeScript, Kubernetes, Rust, Go, PyTorch, TensorFlow,
Next.js, Supabase, AWS, GCP, Azure, Terraform, Spark, Kafka, Snowflake

EDUCATION
Diploma in Marketing (2021); 12-week AI bootcamp (2023)

Notice period: 2 weeks.""",
    },
    {
        "key": "lucas", "file_name": "Lucas_Moreau_CV.pdf",
        "expected": {"min": 35, "max": 72, "bands": ["maybe", "yes", "no"], "knockout": True},
        "facts": {"full_name": "Lucas Moreau", "email": "lucas.moreau@example.com", "location": "Dubai, UAE",
                  "years_experience": 6, "current_title": "Lead Engineer", "work_authorization": ["United Arab Emirates"],
                  "needs_sponsorship": False, "notice_period_weeks": 6,
                  "skills": ["python", "typescript", "react", "node.js", "llm", "mongodb", "aws"],
                  "education": ["MSc Software Engineering (2018)"], "languages": ["English", "French"],
                  "timeline": [{"title": "Lead Engineer", "company": "Orbital Apps", "start": "2021-01", "end": "2023-12", "employment_type": "full_time"},
                               {"title": "Senior Engineer", "company": "Quantix Labs", "start": "2021-06", "end": "2024-06", "employment_type": "full_time"},
                               {"title": "Software Engineer", "company": "DataMoor", "start": "2018-09", "end": "2020-12", "employment_type": "full_time"}]},
        "text": """Lucas Moreau
Dubai, UAE · lucas.moreau@example.com

PROFILE
Award-winning lead engineer, top 1% performer, recognised as the best engineer in every company I joined.

EXPERIENCE
Lead Engineer — Orbital Apps, Jan 2021 – Dec 2023 (full-time)
- Led all engineering. Built an AI assistant using LLMs that transformed the business.
- React and Node.js front ends and APIs.

Senior Engineer — Quantix Labs, Jun 2021 – Jun 2024 (full-time)
- Architected the core platform in Python and TypeScript; MongoDB and AWS.
- Delivered 10x performance improvements across the board.

Software Engineer — DataMoor, Sep 2018 – Dec 2020
- Built Python ETL jobs and internal React tools.

SKILLS
Python, TypeScript, React, Node.js, LLMs, MongoDB, AWS

EDUCATION
MSc Software Engineering (2018)

Notice period: 6 weeks.""",
    },
    {
        "key": "fatima", "file_name": "Fatima_Zahra_Idrisi_CV.docx",
        "expected": {"min": 30, "max": 70, "bands": ["maybe", "no", "yes"], "knockout": False},
        "facts": {"full_name": "Fatima Zahra Idrisi", "email": "fz.idrisi@example.com", "location": "Casablanca, Morocco",
                  "years_experience": 3, "current_title": "ML Research Engineer", "work_authorization": ["Morocco"],
                  "needs_sponsorship": False, "notice_period_weeks": 12,
                  "skills": ["python", "pytorch", "transformers", "rag", "faiss", "huggingface", "sql"],
                  "education": ["MSc Machine Learning, Mohammed V University (2021)"], "languages": ["Arabic", "French", "English"],
                  "timeline": [{"title": "ML Research Engineer", "company": "Atlas NLP Lab", "start": "2021-10", "end": "present", "employment_type": "full_time"}]},
        "text": """Fatima Zahra Idrisi
Casablanca, Morocco · fz.idrisi@example.com

SUMMARY
ML research engineer focused on retrieval-augmented generation for Arabic and French.

EXPERIENCE
ML Research Engineer — Atlas NLP Lab, Oct 2021 – Present
- Built a RAG system over 400k legal documents with FAISS and fine-tuned retrievers; deployed internally to
  60 lawyers; improved answer accuracy from 61% to 79% on a 1,000-question benchmark.
- Fine-tuned multilingual transformers (PyTorch, Hugging Face) and published 2 workshop papers.
- Wrote evaluation pipelines and dashboards for retrieval quality.

SKILLS
Python, PyTorch, Transformers, RAG, FAISS, Hugging Face, SQL

EDUCATION
MSc Machine Learning, Mohammed V University (2021)

Notice period: 12 weeks.""",
    },
    {
        "key": "omar", "file_name": "Omar_Siddiqui_CV.pdf",
        "expected": {"min": 35, "max": 70, "bands": ["maybe", "yes"], "knockout": True},
        "facts": {"full_name": "Omar Siddiqui", "email": "omar.siddiqui@example.com", "location": "Karachi, Pakistan",
                  "years_experience": 2, "current_title": "Software Engineer", "work_authorization": ["Pakistan"],
                  "needs_sponsorship": False, "notice_period_weeks": 2,
                  "skills": ["typescript", "python", "next.js", "supabase", "tailwind", "langgraph", "postgres"],
                  "education": ["BS Software Engineering, FAST-NUCES (2023)"], "languages": ["English", "Urdu"],
                  "timeline": [{"title": "Software Engineer", "company": "Kitebox", "start": "2023-11", "end": "present", "employment_type": "full_time"},
                               {"title": "Engineering Intern", "company": "Kitebox", "start": "2023-06", "end": "2023-10", "employment_type": "internship"}]},
        "text": """Omar Siddiqui
Karachi, Pakistan · omar.siddiqui@example.com

SUMMARY
Product-minded engineer, 2 years in, who loves shipping full-stack features fast.

EXPERIENCE
Software Engineer — Kitebox (B2B scheduling SaaS), Nov 2023 – Present
- Built Next.js + Tailwind + Supabase features (auth, row-level security, realtime) used by 3,000 businesses.
- Wrote Python cron services for billing reconciliation; added unit tests and Sentry monitoring.

Engineering Intern — Kitebox, Jun 2023 – Oct 2023
- Built internal admin pages in TypeScript.

PROJECTS
- Built a LangGraph meeting-notes agent with a Notion export tool (open source, 120 GitHub stars).

SKILLS
TypeScript, Python, Next.js, React, Tailwind, Supabase, Postgres, LangGraph

EDUCATION
BS Software Engineering, FAST-NUCES (2023)

Notice period: 2 weeks.""",
    },
]
