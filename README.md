# JobPulse — African Tech Job Market Intelligence Platform

**A full-stack data engineering & AI platform analyzing tech job postings across African markets.**

---

## 🎯 Project Vision

JobPulse is a comprehensive intelligence platform that collects, cleans, and analyzes African tech job market data to provide:

- **Market Intelligence**: Regional skills demand, salary distributions, career pathways
- **CV Analysis**: Upload your CV, extract skills, identify gaps, get personalized job matches
- **Job Recommendations**: Hybrid weighted scoring matching skills, experience, and location
- **Course & Interview Prep**: Personalized learning resources and interview practice platforms
- **Career Insights**: Skill distribution by seniority, geographic demand, remote opportunity scores
- **AI-Powered Assistant**: RAG-based chatbot answering market questions grounded in real data

---

## 🏗️ Architecture

```
jobpulse/
├── data/                       # Data pipeline artifacts
│   ├── raw/                    # Individually scraped/collected CSV sources
│   ├── processed/              # Ingested, cleaned & feature-engineered Parquet files
│   ├── analytics/              # Pre-computed analytics JSON (career pathways, skill matrices)
│   ├── external/               # Datasets pulled in from sibling projects
│   ├── techmap/                # External TechMap Kenya job data (JSONL / gzipped JSONL)
│   └── archive/                # Older/superseded master datasets
├── notebooks/                  # CRISP-DM analysis notebook with EDA visualizations
├── reports/                    # Historical run reports
├── scripts/                    # Command-line entry points
│   ├── run_scrapers.py         # Scraper suite orchestrator
│   ├── run_pipeline.py         # Full pipeline: TechMap merge + stages 1-4 (recommended)
│   ├── merge_techmap.py        # Ingest TechMap JSONL into pipeline schema
│   ├── merge_csvs.py           # Merge schema-conformant CSVs, dedup on job_id
│   ├── merge_jobpulseke.py     # Merge in the sister jobpulseKe Kenya dataset
│   ├── merge_public_datasets.py# Merge in public HuggingFace job datasets
│   ├── run_stage1_ingestion.py # Stage 1: load + validate + filter -> Parquet
│   └── run_stage2_cleaning.py  # Stage 2: geo-normalize, dedupe -> Parquet
├── src/                        # Core application logic
│   ├── config.py               # Pipeline config (Stages 1–4): paths, schema, taxonomies
│   ├── scraping_config.py      # Scraper-suite config: schema, crawl politeness, keywords
│   ├── collectors/              # Site-specific scrapers (Stage 0 — data collection)
│   ├── utils/                   # Shared helpers for collectors
│   ├── ingestion/               # Stage 1: Data Loading & Ingestion
│   ├── processing/              # Stage 2: Cleaning, Geo-Normalization & Deduplication
│   ├── nlp/                     # Stage 3: Skill & Metadata Extraction
│   ├── analytics/               # Stage 4: Feature Engineering & Aggregations
│   ├── pipeline/                # Orchestration scripts for Kenya-specific collectors
│   └── rag/                     # RAG assistant (retrieval + LLM generation)
│       ├── llm.py               # Ollama wrapper, streaming generator
│       ├── assistant.py         # Question detection + streaming answer composition
│       ├── retriever.py         # TF-IDF / sentence-transformers retrieval
│       ├── vector_store.py      # numpy-based vector store
│       ├── embeddings.py        # Dual embedder (SentenceTransformer + TF-IDF)
│       ├── config.py            # RAG optimization config
│       └── validation.py        # Query validation
├── ui/
│   ├── jobpulse-backend/        # FastAPI backend
│   │   └── jobpulse-backend/
│   │       ├── app/
│   │       │   ├── main.py      # FastAPI app with all routers
│   │       │   ├── api/         # API endpoints (auth, jobs, cv, rag, dashboard, career-insights)
│   │       │   ├── models/      # SQLAlchemy models (User, Job, Skill, Resume)
│   │       │   ├── schemas/     # Pydantic request/response schemas
│   │       │   ├── services/    # Business logic (job_service, cv_service, recommender)
│   │       │   ├── ml/          # ML components (skill extractor, metadata extractor)
│   │       │   └── recommender/ # Job recommender + course/interview recommendations
│   │       └── .env             # Configuration (SQLite, CORS, JWT)
│   └── jobpulse-unified-app2.0/ # React frontend
│       ├── src/
│       │   ├── App.jsx          # Router with all pages
│       │   ├── pages/           # Dashboard, CVAnalyzer, SkillsExplorer, CareerInsights, Assistant
│       │   ├── components/      # Reusable UI components
│       │   ├── api/             # API client functions
│       │   └── state/           # React Context (AppContext, AuthContext)
│       └── vite.config.js       # Vite config with proxy to backend
└── start.sh                     # One-command launcher (backend + frontend)
```

---

## 🚀 Quick Start

### Prerequisites

- Python 3.12+ (Conda `deepLearning` env or venv)
- Node.js 18+ (for frontend)

### One-Command Launch (Linux/Mac)

```bash
./start.sh
```

This starts both backend (port 8000) and frontend (port 5173).

### Manual Setup (All Platforms)

Use this method if `./start.sh` doesn't work (e.g. Windows, permission errors).

You need **two separate terminals** running at the same time.

#### Terminal 1 — Backend

```bash
cd ui/jobpulse-backend/jobpulse-backend

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate        # Linux/Mac
# .venv\Scripts\activate         # Windows (cmd)
# .venv\Scripts\Activate.ps1     # Windows (PowerShell)

# Install dependencies
pip install -r requirements.txt

# Set environment variables (defaults work for local dev)
export DATABASE_URL="sqlite:///./jobpulse.db"
export SECRET_KEY="dev-secret-change-in-production"
export GOOGLE_CLIENT_ID="your-google-web-client-id"
export ADMIN_EMAILS="admin@example.com"

# Start the backend server
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

On **Windows cmd** (without bash), set env vars with:
```cmd
set DATABASE_URL=sqlite:///./jobpulse.db
set SECRET_KEY=dev-secret-change-in-production
set GOOGLE_CLIENT_ID=your-google-web-client-id
set ADMIN_EMAILS=admin@example.com
```

On **Windows PowerShell**:
```powershell
$env:DATABASE_URL="sqlite:///./jobpulse.db"
$env:SECRET_KEY="dev-secret-change-in-production"
$env:GOOGLE_CLIENT_ID="your-google-web-client-id"
$env:ADMIN_EMAILS="admin@example.com"
```

#### Terminal 2 — Frontend

```bash
cd ui/jobpulse-unified-app2.0
npm install          # only needed on first run or if node_modules/ is missing
npm run dev
```

### Access Points

| Service | URL | Description |
|---------|-----|-------------|
| Frontend | http://localhost:5173 | React application |
| Backend API | http://localhost:8000 | FastAPI REST API |
| API Docs | http://localhost:8000/docs | Swagger UI documentation |
| ReDoc | http://localhost:8000/redoc | Alternative API documentation |

---

## 📋 Data Pipeline Stages

### Stage 0: Data Collection (Scraping)

Site-specific scrapers under `src/collectors/`, orchestrated by `scripts/run_scrapers.py`.
See the [complete scraper guide](docs/SCRAPERS_GUIDE.md) for the registered collectors, shared helpers, standalone modules, and pipeline flow.

Counts below are the unioned master (`data/processed/master_full.csv`) after the latest full pipeline run (2026-09-30):

| Source | Records | Region |
|--------|---------|--------|
| LinkedIn (guest) | 3,786 | Global (African filters) |
| Jobberman | 2,726 | Nigeria |
| TechMap (27 portals) | 1,427 | Kenya |
| HotNigerianJobs | 1,226 | Nigeria |
| MyJobMag | 1,542 | Africa-wide |
| WeWorkRemotely | 145 | Remote jobs |
| RemoteOK | 95 | Remote tech jobs |
| BrighterMonday | 94 | East Africa (Kenya, Tanzania, Uganda, Rwanda) |
| Jobicy | 75 | Remote jobs |
| Fuzu | 39 | East Africa |
| Indeed | 16 | Global (African filters) |
| JobWebKenya | 7 | Kenya |
| Talent.com | 7 | Global aggregator |
| HuggingFace datasets | 6,910 | Public datasets (master_full only) |
| CareerJet / Careers24 / PNet | 0 this run | Global aggregators (blocked/structure change) |

### Stage 1: Data Loading & Ingestion

```bash
python scripts/run_stage1_ingestion.py
```

- Loads merged master CSV
- Validates against 22-column schema
- Fills empty descriptions, filters to African/remote-eligible jobs
- Exports to timestamped Parquet files

### Stage 2: Data Cleaning & Deduplication

```bash
python scripts/run_stage2_cleaning.py
```

- Standardizes country/city names
- ISO-8601 date format standardization
- Fuzzy-match deduplication (threshold: 0.85)
- Exports cleaned dataset

### Stage 3: NLP Pipeline & Skill Extraction

```python
from src.nlp import run_stage_3_nlp_extraction
```

- **600+ skills** across 8 categories (programming, frameworks, cloud, databases, AI/ML, etc.)
- Context-aware matching to avoid false positives
- Title-based extraction when descriptions are empty
- Metadata extraction (experience, education, certifications, seniority)

### Stage 4: Feature Engineering & Analytics

```python
from src.analytics.stage4_orchestrator import run_stage_4_analytics
```

- Salary normalization to USD
- Remote eligibility flags
- Experience bucketing (Entry/Mid/Senior/Lead)
- Skill × Region matrix generation
- Career pathway analysis

### Run Full Pipeline

```bash
# Full data pipeline: scraping + merge + ingestion + cleaning + NLP + analytics + RAG index
python scripts/run_complete_pipeline.py

# Reuse existing scraped data, then run processing through RAG index build
python scripts/run_complete_pipeline.py --no-scrape

# Preview all stages without running them
python scripts/run_complete_pipeline.py --dry-run

# Scrapers only
python scripts/run_complete_pipeline.py --scrape-only
```

The runner preserves generated datasets and analytics, cleans up only its temporary Stage 1 marker, and stops immediately if a stage fails. It is data-only: it does not start the backend/frontend or ingest into an already-running backend database. Restart the backend after building the RAG index; an already-populated database needs its own explicit refresh.

---

## 🖥️ Frontend Pages

| Page | Route | Description |
|------|-------|-------------|
| Dashboard | `/` | Market overview with top skills, geographic demand, skill demand trends, remote trends |
| CV Analyzer | `/cv` | Upload CV, view extracted skills, skill gaps, job matches, courses, interview prep |
| Profile | `/profile` | Manage account details and access your saved CV |
| Skills Explorer | `/skills` | Searchable/filterable table of all skills with demand %, growth rate |
| Career Insights | `/career-insights` | Career progression paths, skills by seniority, geographic demand, remote scores |
| AI Assistant | `/assistant` | RAG-powered chatbot with streaming responses for market questions |
| Admin panel | Admin-only navigation | Platform overview and searchable job status management |
| Auth | `/auth` | Sign in or create an account with verified Google sign-in |

Admin access is granted to verified Google accounts whose email addresses are listed in the backend's comma-separated `ADMIN_EMAILS` environment variable. The backend enforces this allowlist for all admin API requests.

The admin panel includes quarterly observed job-posting and JobPulse-discovery counts, skill or exact job-title demand shares over time, plus enabled-account and successful Google sign-in activity. Demand is the share of dated job postings containing a skill or matching an exact title in each quarter; the chart switches between skills and exact titles, with independently selectable leading series. Its Y-axis auto-fits the selected series or can be set to a fixed maximum from 0.5% to 100%. Role titles retain seniority and other wording, while case and surrounding whitespace are normalized. Sign-in history starts when this feature is deployed; older accounts have no backfilled last-sign-in timestamp. The posting-date series excludes listings without `posted_at`, reports date coverage, and omits the current incomplete quarter.

---

## 🔌 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/auth/config` | GET | Public Google OAuth client configuration |
| `/api/auth/google` | POST | Verify Google ID token and sign in or create account |
| `/api/auth/me` | GET | Get current user profile |
| `/api/admin/overview` | GET | Admin-only platform and job-source metrics |
| `/api/admin/market-series` | GET | Admin-only complete-quarter job posting/discovery, skill/title demand series, and posting-date coverage |
| `/api/admin/users` | GET | Admin-only searchable accounts with enabled state and last sign-in |
| `/api/admin/jobs` | GET | Admin-only searchable and filterable job listings |
| `/api/admin/jobs/{id}/status` | PATCH | Admin-only job status update with status history |
| `/api/profile` | GET/PATCH | View/update the signed-in user's profile and CV metadata |
| `/api/cv/upload` | POST | Upload CV for analysis |
| `/api/cv/latest` | GET | Restore the latest saved CV analysis after sign-in |
| `/api/cv/{id}/file` | GET | Download the signed-in user's saved CV |
| `/api/cv/{id}/analyze` | POST | Trigger CV analysis |
| `/api/recommendations` | GET | Get course/interview recommendations |
| `/api/jobs/recommended` | GET | Get personalized job matches |
| `/api/jobs` | GET | Search and filter jobs |
| `/api/jobs/skills/demand` | GET | Skill demand analytics |
| `/api/dashboard` | GET | Market intelligence data |
| `/api/dashboard/skill-trend` | GET | Skill demand time series (monthly) |
| `/api/career-insights` | GET | Career progression & skill distribution |
| `/api/rag/ask` | POST | Query the AI assistant |
| `/api/rag/ask-stream` | POST | Stream AI assistant responses (SSE) |

---

## 🤖 RAG Assistant

The AI assistant combines **RAG**, live database aggregates, and an Ollama language model. Retrieved postings and SQL aggregates remain the source of job-market facts.

### How It Works

```
User question
    │
    ▼
Question type detection and follow-up resolution
    │
    ▼
Retrieve relevant postings + aggregate current market data
    │
    ▼
Ollama model answers from that evidence
    ├── Model unavailable ──▶ grounded template fallback
    └── Recent conversation is sent per request; the server keeps no shared chat history
```

### Question Types

| Question Type | Example | Response Method |
|---------------|---------|-----------------|
| Market Intelligence | "What are the most in-demand skills in Kenya?" | SQL aggregation + evidence-grounded LLM answer |
| Role Demand | "What are the most needed roles in Nigeria?" | SQL aggregation + evidence-grounded LLM answer |
| Skill Inquiry | "What skills do I need for machine learning?" | LLM / template with role-skill inference |
| Job Search | "Find remote Python developer jobs" | LLM / template |
| Career Advice | "How do I become a senior data engineer?" | LLM / template |

### LLM Integration (Ollama)

- **Default model**: `qwen2.5:0.5b`; override with `RAG_MODEL`
- **Fallback**: Template-based answers when Ollama is unavailable
- **Grounding**: Retrieved job postings and SQL aggregates are supplied as evidence; the model is instructed not to invent facts
- **Conversation**: The browser sends the recent turns with each request; conversation history is not shared between users or stored server-side
- **Streaming**: SSE (Server-Sent Events) for progressive token rendering
- **Config**: Temperature 0.3, top_p 0.85, 2048 token context, 220 max output tokens

```bash
# Install Ollama
curl -fsSL https://ollama.com/install.sh | sh

# Pull the default model
ollama pull qwen2.5:0.5b

# Start Ollama (listens on all interfaces for Docker)
OLLAMA_HOST=0.0.0.0 ollama serve &
```

### Embedding Backends (torch · ONNX · TF-IDF)

The same model (`all-MiniLM-L6-v2`) runs in three ways, chosen automatically
by `src/rag/embeddings.py`, so the index built in one environment is always
queryable in another (identical weights, identical pooling):

| Environment | Runtime | Why |
|-------------|---------|-----|
| Local / pipeline | `sentence-transformers` (torch) | full stack already installed |
| Docker image (Compose, Railway, Render) | **ONNX Runtime** (`src/rag/onnx_encoder.py`) | torch is ~1GB and was dropped from the service requirements in `80dfb16`; `onnxruntime` + `transformers` cost ~150MB |
| Any environment without either | TF-IDF | honest keyword-only fallback |

- The ONNX weights are **baked into the image at build time** (`/app/onnx_model`), so the container loads the semantic index offline; locally they download once to `~/.cache/jobpulse/onnx-models/`.
- The **built index** (`data/rag/vectors.npy` + `metadata.parquet`, committed by the pipeline) is baked too — startup only *loads* it. Re-embedding the whole corpus at boot peaks around ~2GB (ONNX Runtime's arena scales with batch × sequence length) and gets memory-limited hosts like Railway to SIGKILL the container. Query-time embedding runs in batches of `RAG_ONNX_BATCH_SIZE` (default 32) and stays in the low tens of MB.
- Override the model location with `RAG_ONNX_MODEL_DIR`.
- Parity check: torch vs ONNX cosine = 1.0 (max abs diff ~1.6e-07), top-3 retrieval identical.
- Image-only Python deps live in `ui/jobpulse-backend/jobpulse-backend/requirements-image.txt`.

### Architecture Files

| File | Purpose |
|------|---------|
| `src/rag/llm.py` | Ollama wrapper, system prompt, streaming generator |
| `src/rag/assistant.py` | Question detection, streaming answer composition |
| `src/rag/retriever.py` | TF-IDF / sentence-transformers retrieval, threading lock |
| `src/rag/vector_store.py` | numpy-based vector store (brute-force cosine similarity) |
| `src/rag/embeddings.py` | Dual embedder (SentenceTransformer torch/ONNX + TF-IDF fallback) |
| `src/rag/onnx_encoder.py` | Torch-free all-MiniLM-L6-v2 encoder (ONNX Runtime) for the slim images |
| `src/rag/config.py` | RAG optimization config (context size, token limits) |
| `src/rag/validation.py` | Query input validation |

---

## 🛠️ Technology Stack

| Layer | Technology |
|-------|-----------|
| **Scraping** | Python, BeautifulSoup4, Cloudscraper, Tenacity |
| **Data Processing** | Pandas, Polars, PyArrow, NumPy, SciPy |
| **NLP** | Custom regex-based SkillExtractor (600+ skills, 15 categories), MetadataExtractor |
| **ML** | Scikit-learn (LogisticRegression for tech category classification) |
| **Embeddings** | Sentence-Transformers `all-MiniLM-L6-v2` — torch locally, ONNX Runtime in Docker images, TF-IDF fallback |
| **Vector Store** | Custom numpy brute-force cosine similarity (~6k docs, sub-ms search) |
| **LLM** | Ollama + `qwen2.5:0.5b` (local, ~300MB RAM, fallback to templates) |
| **Backend** | FastAPI, SQLAlchemy 2.0, SQLite (dev) / PostgreSQL (prod) |
| **Auth** | JWT (python-jose), bcrypt password hashing |
| **Frontend** | React 19, Vite 8, TailwindCSS 4, React Router 7, Recharts |
| **Deployment** | Docker Compose, `start.sh` launcher |

---

## 📊 Dataset Info

**Last refreshed**: 2026-09-30 (full pipeline run — scrape → merge → Stages 1–4 → RAG rebuild)

- **Total Records**: 18,095 in `master_full.csv` (backend/UI dataset) · 9,766 in the Africa master · 8,521 cleaned & NLP-enriched
- **Schema**: 22 columns including `job_title`, `company`, `job_description`, `country`, `work_mode`, etc.
- **Countries Covered**: 20+ (Nigeria, Kenya, Ghana, South Africa, Egypt, Rwanda, Uganda, Morocco, Senegal, Global Remote)
- **Data Sources**: 15 scrapers + TechMap (27 portals) + HuggingFace public datasets (40 distinct source labels after merge)
- **Skills Extracted**: 600+ across 8 categories
- **Date Coverage**: 32% of records have posting dates (used for skill demand time series)
- **Analytics Files**: Pre-computed JSON under `data/analytics/` (career pathways, skill matrices, remote trends)

---

## 🚀 Deploying a Data Refresh (production)

### Daily Railway ingestion

The `Automated job ingestion` GitHub Actions workflow scrapes job sources
daily at 02:00 Nairobi time and sends only that run's listings to the Railway
backend. Matching snapshot rows retain richer existing fields; new rows are
added without re-uploading the full dataset. The workflow only upserts jobs:
it does not remove listings when a source is temporarily unavailable.

Before enabling the schedule:

1. Generate a long random token locally, for example with
   `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
2. Set `AUTOMATED_INGEST_TOKEN` to that value in the Railway backend service.
3. Add GitHub Actions repository secrets `JOBPULSE_INGEST_TOKEN` (the same
   value) and `JOBPULSE_API_URL` (the HTTPS Railway backend base URL, without
   `/api`).
4. Merge the workflow into the repository's default branch (`master`) to
   activate the schedule. You can also start it manually with
   `workflow_dispatch`.

The first scheduled run occurs after the workflow is available on the default
branch. The schedule uses 23:00 UTC because GitHub Actions cron is UTC (02:00
the following day in Nairobi). A run with no scraped listings fails before
uploading anything. Configure the token in both services before enabling the
workflow; rotate both values together if it is ever exposed.

### One-time snapshot deployment

The local Compose stack mounts `./data`, but its database skips auto-ingestion
once it already contains jobs. Refresh it from the latest pipeline data before
exporting the snapshot:

```bash
FORCE_REINGEST=true ./start.sh
```

Wait for `Auto-ingest complete` in the backend log, then stop the local
services. The **deployed** stack has its own database and image, so it needs
the explicit snapshot steps below:

1. **Export the exact local app dataset**
   ```bash
   python scripts/export_deployment_snapshot.py
   ```
   This writes `data/processed/deployment_snapshot.csv` from the local
   `start.sh` database, including extracted skills and remote flags. Railway's
   backend image includes this snapshot and selects it when it has more rows
   than the pipeline master.

2. **Deploy the snapshot**
   ```bash
   git add data/processed/deployment_snapshot.csv
   git commit -m "data: refresh deployment job snapshot"
   git push origin Francis
   git checkout master
   git merge Francis
   git push origin master
   ```
   Merge into the branch connected to Railway if it differs from `master`.
   Vercel redeploys from `master` (`.github/workflows/deploy.yml`); Railway
   rebuilds the backend image from its connected branch.

3. **Refresh the Railway database once**: temporarily set
   `FORCE_REINGEST=true` in the Railway backend service and redeploy. Check
   logs for `Auto-ingest complete`; then remove the variable and redeploy.
   Existing jobs are updated by source and ID, and newly exported jobs are
   added without duplicating matching records.

   Local Compose equivalent:
   ```bash
   FORCE_REINGEST=true docker compose up -d backend
   ```

4. **Verify** the live and local counts match:
   ```bash
   curl -s "$API/api/jobs?page=1&limit=1" | jq .total
   python -c "import pandas as pd; print(len(pd.read_csv('data/processed/deployment_snapshot.csv')))"
   ```

---

## 📓 Notebook

The CRISP-DM analysis notebook at `notebooks/notebook.ipynb` includes:

- **Business Understanding**: Problem statement, objectives, success criteria
- **Data Understanding**: Collection summary, schema definition, quality assessment
- **Data Preparation**: Pipeline stages, execution instructions
- **EDA Visualizations**: 13 sections with charts covering:
  - Geographic distribution (country, work mode)
  - Source distribution
  - Employment type & experience analysis
  - Tech category distribution
  - Top hiring companies
  - Seniority level analysis
  - Skill analysis (top skills, categories)
  - Skill demand heatmap by country
  - Work mode by country
  - Skill richness analysis
  - Job posting trends over time
  - Correlation analysis
  - EDA summary dashboard
- **NLP & Skill Extraction**: Engine overview, metadata extraction
- **Modeling**: Classifier, recommender, RAG engine descriptions
- **Evaluation**: Data quality metrics, skill extraction metrics
- **Deployment**: Running instructions, API endpoints, frontend pages

---

## ⚠️ Known Issues

- **Work mode data**: ~75% of records have `unknown` work mode (inferred from descriptions when available)
- **Employment type**: Only ~21% of records have explicit employment type data
- **Date coverage**: ~58% of records have posting dates (sparse historical data for time series)
- **Blocked sources**: CareerJet, Careers24 and PNet returned no rows in the latest run (anti-bot / structure change); Talent.com KE listing layout changed (country subdomains mostly dead)
- **Skill taxonomy**: Some niche skills may not be captured in the 600+ taxonomy
- **RAG preload**: Backend takes ~25s to start (loads sentence-transformers model + warms up Ollama)

---

## 📝 Development Notes

- **Step Gating Rule**: Each stage is designed to be completed and spot-checked before proceeding to the next
- **Geographic Scope**: African countries + remote-eligible roles
- **Performance Target**: Handle 100k+ records efficiently without memory overhead
- **Backend Environment**: Uses Conda `deepLearning` env (not `.venv`) for ML dependencies
- **Data Auto-Ingest**: Backend auto-ingests latest `jobpulse_cleaned_*.parquet` on startup
- **Streaming SSE**: Assistant uses Server-Sent Events for progressive token rendering
- **Startup ID**: Backend generates UUID on startup; frontend validates on mount for server restart detection
- **Frontend Proxy Bypass**: `askRAGStream` fetches directly from `http://localhost:8000` to avoid Vite proxy buffering

---

## 📄 License

Proprietary — African Tech Jobs Intelligence Platform

**Moringa School DSF-FT16 Capstone Project**
