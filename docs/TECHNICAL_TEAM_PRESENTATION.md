# JobPulse: Technical Team Briefing

**Audience:** engineering, data, product, and operations teams  
**Suggested presentation time:** 12–15 minutes, plus questions  
**Repository state covered:** `master` after the `Francis` merge on 30 November 2026

**Editable slide deck:** [JobPulse_Technical_Team_Presentation.pptx](../JobPulse_Technical_Team_Presentation.pptx)

## 1. Opening: what JobPulse does

> JobPulse is a job-market intelligence and career-support platform focused on
> technology roles across African markets. It collects public job-posting
> data, normalizes and analyzes it, then serves market insights, job search
> and recommendations, CV analysis, and a retrieval-grounded assistant through
> a web application and API.

The project addresses two related needs:

1. **Market view:** aggregate fragmented job postings into a searchable,
   comparable picture of skills, locations, work modes, and opportunities.
2. **Candidate view:** help a person understand their CV against the available
   market and discover relevant roles and learning resources.

JobPulse is a decision-support product, not an employment guarantee or an
automated hiring system. Extracted skills and scores are estimates based on
rules and available posting text.

## 2. Suggested talk track

### Slide 1 — The problem and product (1 minute)

Job information is scattered across boards, countries, and formats. JobPulse
creates a common data layer from those sources and exposes it through
market-analysis and candidate-facing workflows.

### Slide 2 — End-to-end architecture (2 minutes)

Show the diagram below. Emphasize that data collection and processing are
separate from serving the live application. The repository contains both the
pipeline and the backend/frontend, but running a pipeline does not by itself
refresh an already-populated production database.

### Slide 3 — Data pipeline and quality controls (2 minutes)

Explain the five processing stages after collection: ingestion, cleaning,
NLP enrichment, analytics, and RAG indexing. Job identifiers and deduplication
help make repeated collection runs manageable. Source availability and missing
fields remain real quality constraints.

### Slide 4 — Application and user journeys (2 minutes)

Walk through the dashboard, job/skill exploration, Google sign-in, CV upload
and analysis, personalized recommendations, and the assistant. Point out
which outputs are deterministic and which use an LLM.

### Slide 5 — RAG assistant (2 minutes)

Explain retrieval, database-backed aggregates for count-oriented market
questions, and Ollama generation. Retrieved postings and market data are
evidence; generation is not the system of record. The assistant streams
responses and accepts a limited amount of client-supplied conversation context.

### Slide 6 — Deployment, freshness, and limits (2 minutes)

Discuss the Docker-based backend, frontend deployment workflow, persistent
database, and explicit data-refresh procedure. Be clear about the distinction
between a data file being committed and those records being loaded into the
live database.

### Slide 7 — Questions and next steps (1–4 minutes)

Use the Q&A section below. Close with the highest-value next steps: data
freshness observability, a repeatable production refresh, evaluation, and
clear ownership of deployment configuration.

## 3. Architecture at a glance

```mermaid
flowchart LR
    subgraph Sources
        S[Public job boards and APIs]
        T[TechMap data]
        H[Public datasets]
    end

    subgraph Pipeline["Collection and data pipeline"]
        C[Scrapers and source adapters]
        M[Merge and deduplicate]
        I[Ingest and validate]
        L[Clean and normalize]
        N[Extract skills and metadata]
        A[Analytics outputs]
        R[Build RAG index]
    end

    subgraph Serving["Serving layer"]
        F[React web application]
        B[FastAPI backend]
        DB[(SQLite locally / PostgreSQL in production)]
        O[Ollama language model]
        E[Local or S3-compatible CV storage]
    end

    S --> C
    T --> M
    H --> M
    C --> M --> I --> L --> N
    N --> A
    N --> R
    F <--> B
    B <--> DB
    B --> R
    B --> O
    B --> E
```

The diagram shows the logical system. The precise production topology
(provider, branch, environment variables, model host, and persistent storage)
must be confirmed in the deployment dashboards; repository configuration alone
does not prove a live service is healthy or current.

## 4. Main project components

### 4.1 Collection and data pipeline

- **Collectors:** source-specific parsers under `src/collectors/`; the
  documented production registry runs 15 collectors. Shared helpers handle
  stable IDs, text cleanup, location/work-mode hints, and a canonical schema.
- **Record contract:** 22 fields including `job_id`, source, title, company,
  description, location, country, work mode, salary text/currency, dates,
  skills-related categories, URL, and scrape timestamp.
- **Collection behavior:** HTTP/API/RSS/HTML sources use request sessions,
  bounded retries and polite delays. Parsers rely on received HTML/API
  responses; browser-only JavaScript content may not be visible to them.
- **Merge:** scraper results, TechMap JSONL, and existing masters are merged
  and deduplicated on `job_id`. Public datasets may also contribute to the
  broader processed master.
- **Processing stages:**
  1. Stage 1 loads, validates, filters, and writes timestamped Parquet.
  2. Stage 2 normalizes fields and locations and removes duplicates.
  3. Stage 3 extracts skills and job metadata.
  4. Stage 4 builds features and analytics such as salary segments, skill by
     region, seniority, remote trends, and career pathways.
  5. The complete-pipeline wrapper rebuilds the RAG index after the pipeline.

Useful entry points include `scripts/run_scrapers.py`,
`scripts/run_pipeline.py`, `scripts/run_complete_pipeline.py`,
`scripts/merge_techmap.py`, `src/ingestion/`, `src/processing/`,
`src/nlp/`, and `src/analytics/`.

The complete-pipeline runner is **data-only**. It does not start the web
services or write into an already-running backend database.

### 4.2 Backend

The backend is a FastAPI service in
`ui/jobpulse-backend/jobpulse-backend/`. It exposes API routes for:

- Google authentication, JWT sessions, profile management, and saved CVs.
- Job search, detail, status history, skills demand, and ingestion.
- Dashboard and career insights.
- CV upload, analysis status/results, and recommendations.
- RAG question answering, streaming, and health checks.

SQLAlchemy models represent users, profiles, jobs, skills, resumes, analyses,
recommendations/predictions, and job status history. SQLite is useful for local
development and tests; production configuration is intended for PostgreSQL.

At startup the service initializes database metadata, loads its model
registry, attempts automatic job ingestion, and preloads the assistant. When
an existing database already contains jobs, startup skips data ingestion
unless `FORCE_REINGEST` is enabled.

### 4.3 CV analysis and recommendations

1. An authenticated user uploads a PDF or DOCX (the configured maximum is
   10 MB).
2. The original file is saved through the configured storage backend.
   Local storage is available; S3-compatible storage is intended for durable
   production deployments.
3. Analysis extracts text and applies rule/keyword-based skill and metadata
   extraction. Analysis runs through the task path when available, with an
   in-process background fallback for local environments without a broker.
4. Results include extracted skills, stated experience, education,
   certifications, seniority, and possible skill gaps.
5. The displayed CV score is a **deterministic composite**, not a trained
   prediction: up to 40 points for skill breadth, 25 for experience, 20 for
   education, and 15 for certifications.
6. Job matching uses the project's deterministic weighted recommender.
   Course and interview-resource suggestions are derived from skill gaps.

The original CV is a private user document, distinct from the generated
analysis metadata. Authenticated ownership checks protect profile/CV reads and
downloads.

### 4.4 RAG assistant

The assistant combines:

- **Retrieval:** a local vector index and metadata for relevant job postings.
- **Market aggregates:** database queries for market-intelligence questions
  such as skill and role demand.
- **Generation:** Ollama, using the configured `RAG_MODEL` (default
  `qwen2.5:0.5b`), with a grounded-template/database fallback for supported
  cases when the model is unavailable.
- **Streaming:** Server-Sent Events for incremental responses.
- **Conversation context:** a bounded recent history is sent with the request;
  the backend does not keep shared conversation history between users.

The embedding stack supports sentence-transformers for local pipeline work,
ONNX Runtime in slim Docker images, and TF-IDF as a fallback. The committed
index uses 14,830 vectors of 384 float32 dimensions. Retrieval results are
evidence, not a guarantee that every generated statement is correct.

The fine-tuning experiment was not retained as an active workflow. Its
small, eight-question comparison favored the original RAG model: expected
fact coverage was 81.5% for the base model versus 77.8% for the fine-tuned
model, while the benchmark's unsupported-claim proxy reported 0% versus 50%.
These are limited, automatic benchmark measures—not a broad quality study.

### 4.5 Frontend

The single-page React application is under
`ui/jobpulse-unified-app2.0/`. Its main experiences are:

- Landing and Google authentication.
- Market dashboard and job/skill demand exploration.
- Career insights.
- CV analysis and personalized job/resource recommendations.
- Profile and saved CV access.
- Assistant page plus a reusable assistant widget.

The frontend uses a shared API client and auth state. On startup it checks the
backend startup identifier and validates a stored user session so stale
sessions can be handled visibly.

The checked-in package manifest currently specifies React 18, React Router 6,
Vite 5, and Tailwind 3. Refer to the package manifest rather than older
high-level stack summaries when discussing exact versions.

## 5. Data and freshness: what is in the repository

The current `master` snapshot contains:

- `data/processed/master_full.csv`: **26,391 data rows** (26,392 lines
  including the header).
- `data/external/jobpulseke_master_africa_tech_jobs.csv`: **18,140 data rows**
  (18,141 lines including the header).
- `data/rag/vectors.npy`: **14,830 × 384** float32 embeddings, with
  corresponding RAG metadata.
- Timestamped analytics outputs under `data/analytics/`.

These are different datasets/artifacts with different purposes. Do not imply
that every row in the complete master has a corresponding RAG vector or that
the Git commit itself refreshed a production database.

The README contains older baseline figures dated 2026-09-30; those figures
should not be presented as the current snapshot counts. Also avoid describing
all collected records as current openings: source pages may be stale, posting
dates are incomplete, and availability/status is not uniformly verified.

## 6. Deployment and operational behavior

### Local development

- `./start.sh` is the documented one-command launcher for local backend and
  frontend development.
- `docker-compose.yml` runs the backend and frontend, mounts project data and
  source for the backend, and accepts `DATABASE_URL`, `RAG_MODEL`, and
  `FORCE_REINGEST` configuration.
- Ollama must be reachable at the configured host for LLM-generated answers;
  the assistant has fallback behavior for supported question types.

### Hosted services and automation

- The repository includes a Render service manifest and documents Railway
  ingestion/refresh operations; confirm which provider and branch are actually
  connected before presenting one as the live production environment.
- A GitHub Actions workflow deploys the frontend to Vercel on pushes to
  `master`, provided the required Vercel secret is configured.
- The scheduled-ingestion workflow is configured for 23:00 UTC (02:00
  Nairobi time). It requires `JOBPULSE_API_URL` and
  `JOBPULSE_INGEST_TOKEN` GitHub secrets and the matching backend token.
  Configuration in the repository does not prove that these secrets are set
  or that a scheduled run has succeeded.

### Refreshing a populated backend database

Committing updated CSVs/indexes and building a new image makes new files
available to the backend container. It does **not** automatically replace
records in a persistent database that already contains jobs. The documented
one-time procedure is:

1. Build/export the intended deployment snapshot when that flow is used.
2. Deploy the image/snapshot to the backend service.
3. Temporarily set `FORCE_REINGEST=true` and redeploy.
4. Confirm `Auto-ingest complete` in backend logs and verify the live count.
5. Remove `FORCE_REINGEST` (or set it to `false`) and redeploy.

The explicit control matters because startup ingestion is skipped for
non-empty databases by default. Check the service's actual environment and
logs before claiming a live data refresh succeeded.

## 7. Security, privacy, and reliability

- Production startup requires a non-placeholder secret key and configured
  Google client ID; production CV storage should use a private durable bucket
  with appropriate credentials and encryption.
- Uploaded CV files are private user documents and should not be exposed via
  public storage URLs. Limit access to authenticated owners and apply
  retention/deletion policies appropriate to the product.
- Keep secrets in deployment secret stores or local environment files, not
  source control. `.env.example` files are templates, not credentials.
- Scrapers depend on third-party websites and can fail when blocked or when
  markup changes. Failed sources should be visible in run logs and data
  freshness reporting.
- A small language model and heuristic retrieval can miss context or generate
  unsupported claims. Show source postings and preserve a non-LLM fallback.
- Startup work includes database initialization, ingestion checks, RAG loading,
  and model availability checks. Monitor startup duration, memory, and health
  endpoints in the target environment.
- Database schema creation currently uses SQLAlchemy metadata creation; the
  backend guide identifies migrations as a needed hardening step before
  sustained production schema evolution.
- JWT logout is stateless in the current design; server-side token revocation
  would require a revocation mechanism if product requirements demand it.

## 8. Evaluation and known limitations

- **Data quality:** work mode, salary, employment type, and posting dates can
  be missing or inconsistent. Some sources are blocked or change page
  structure.
- **Skills:** extraction is taxonomy/keyword based; synonyms, uncommon skills,
  and context can create misses or false positives.
- **CV score:** a transparent deterministic composite; it is not a measure of
  a person's employability and should not be used as an automated hiring
  decision.
- **Classifier:** optional category-classifier availability depends on the
  artifact/configuration. The backend reports availability rather than
  fabricating predictions when unavailable.
- **Recommendations:** matching uses weighted rules and input quality, not a
  learned ranking model.
- **RAG evaluation:** benchmark results use a small case set and automatic
  coverage/hallucination proxies. Human evaluation and larger, representative
  test sets are needed before making quality claims.
- **Operational freshness:** pipeline artifacts and database contents have
  separate refresh paths. A deployment health check does not prove the job
  database has the latest snapshot.
- **Scale:** the current local NumPy vector store uses brute-force cosine
  similarity. Reassess retrieval and indexing design as corpus size and
  concurrency grow.

## 9. Questions to expect—and suggested answers

### Product and scope

**Q: Who is the primary user?**  
A: People exploring African technology roles and teams looking for a
consolidated view of role and skill demand. The application has both a
candidate workflow and market-level views.

**Q: Is this a job board or a source of verified active vacancies?**  
A: It is a market-intelligence and discovery layer over collected postings.
Source freshness and listing availability vary; a user should verify details
at the original posting.

**Q: Does the CV score decide whether someone is qualified?**  
A: No. It is an explainable rule-based composite from detected skills,
experience, education, and certifications. It is not a trained hiring score
and should not be used to screen candidates automatically.

### Data and pipeline

**Q: How do you combine data from different sites?**  
A: Source adapters map available fields to a shared 22-column contract. Stable
source-based identifiers support deduplication, after which cleaning and NLP
stages standardize and enrich records.

**Q: Are these numbers live?**  
A: They are computed from the dataset/database snapshot available to the
specific endpoint. Precomputed analytics and database aggregates can have
different refresh cycles; we should expose timestamps and source counts to
make freshness explicit.

**Q: The file is in Git—does that mean production has the new jobs?**  
A: No. It means the artifact is versioned and can be included in a build.
Existing persistent databases skip startup ingestion unless explicitly
refreshed. We verify the deployment logs and live API count after a refresh.

**Q: Why do the master and RAG index have different row counts?**  
A: They are separate artifacts built for different processing/retrieval paths.
Only records represented in the index can be retrieved semantically. We should
track the build inputs and timestamps together and validate index coverage
before publishing a refresh.

**Q: What happens when a scraper is blocked or a source changes?**  
A: That source may return fewer or no rows. The runner reports outcomes and
the pipeline can continue depending on the failure point. We need run-level
freshness and per-source success metrics so an incomplete refresh is visible.

### AI and recommendations

**Q: Why use RAG instead of asking the LLM directly?**  
A: Retrieval gives the model current job-posting evidence, and database
aggregates provide count-based market facts. The LLM helps phrase answers; it
does not own the underlying job data.

**Q: Can the assistant hallucinate?**  
A: Yes. Evidence grounding and template/database fallbacks reduce risk but do
not eliminate it. Responses should include sources, and quality claims should
be based on representative human-reviewed evaluation.

**Q: Why not use the fine-tuned model?**  
A: In the small same-evidence comparison, it performed worse on measured
expected-fact coverage and the automatic unsupported-claim proxy, while also
being slower. The test was small, so the result is a reason not to adopt it
yet—not proof that fine-tuning can never help.

**Q: Are job recommendations AI predictions?**  
A: The current recommender is deterministic weighted matching across skills,
experience, and location. It is not a trained ranking model.

### Backend and operations

**Q: What happens if Ollama is unavailable?**  
A: RAG health reports model connectivity. Supported market questions can fall
back to database-generated answers; other assistant requests can be unavailable
or use the grounded fallback path depending on the request. We monitor the
assistant health endpoint rather than assuming the model is present.

**Q: How are CVs protected?**  
A: Upload and download routes require authentication and ownership checks;
files use the configured local or object-storage backend. Production should
use private durable storage and a documented retention policy.

**Q: Is analysis synchronous?**  
A: The API accepts the analysis request and returns progress state. It tries
the task queue path, with an in-process background fallback when the broker
isn't available. Production throughput and durability depend on configuring
the worker/broker path.

**Q: What database and storage are used?**  
A: The code supports SQLite locally and PostgreSQL for hosted deployments.
CV files use local storage by default or an S3-compatible backend when
configured. The actual production settings must be confirmed in the hosting
environment.

**Q: Is the scheduled ingestion already active?**  
A: The workflow exists and is scheduled in the repository, but it only works
if its GitHub and backend secrets are configured and the target endpoint is
reachable. We verify run history and backend logs before calling it active.

**Q: What is the next scaling bottleneck?**  
A: Depending on usage, likely candidates are synchronous or in-process CV
fallback work, startup/index memory, source scraping reliability, and
brute-force vector search. Measure first; then add durable workers, ingestion
observability, and an indexed vector store where data and traffic justify it.

## 10. Recommended next steps

1. **Make freshness explicit:** store pipeline run ID, source-level collection
   counts, index build time, and database ingestion time; expose them through
   a health/status endpoint or operations dashboard.
2. **Make refresh repeatable:** define one supported production path from
   source collection through snapshot export, image build, database refresh,
   and count verification. Keep the force-reingest switch temporary.
3. **Reconcile deployment configuration:** document the actual production
   provider, branch, service names, environment variables, and ownership.
4. **Strengthen evaluation:** build a larger, reviewed question set for RAG;
   track citation/source correctness, fact coverage, unsupported claims, and
   latency.
5. **Harden data and privacy operations:** document source terms, retention
   and deletion for CV files, access controls, backup/restore, and incident
   response.
6. **Adopt migrations and service-level monitoring:** replace ad-hoc schema
   creation with managed migrations before schema changes become frequent;
   alert on failed ingestion, startup, model availability, and stale data.

## 11. Repository map for the team

| Area | Key location |
|---|---|
| Main overview and run instructions | `README.md` |
| Scraper implementation guide | `docs/SCRAPERS_GUIDE.md` |
| Scraper registry and shared helpers | `src/collectors/`, `src/utils/`, `src/scraping_config.py` |
| Pipeline orchestration | `scripts/run_pipeline.py`, `scripts/run_complete_pipeline.py` |
| Ingestion, cleaning, NLP, analytics | `src/ingestion/`, `src/processing/`, `src/nlp/`, `src/analytics/` |
| RAG and embeddings | `src/rag/` |
| Backend routes, models, services | `ui/jobpulse-backend/jobpulse-backend/app/` |
| Frontend pages and state | `ui/jobpulse-unified-app2.0/src/` |
| Deployment and automation | `docker-compose.yml`, `render.yaml`, `.github/workflows/` |
| Focused automated tests | `tests/`, `ui/jobpulse-backend/jobpulse-backend/tests/` |

## 12. Closing

> JobPulse connects job collection, data engineering, market analytics, and
> candidate workflows in one system. The foundation is implemented across the
> pipeline, API, and frontend. The most important engineering discipline now
> is to make data freshness, model quality, and production refresh state
> measurable—so the team can distinguish a working code path from a current,
> verified production result.
