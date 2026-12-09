# JobPulse Interview Notes: RAG, APIs, and NLP

## 1. One-Minute Project Summary

> “JobPulse is a full-stack African tech job market intelligence platform. It scrapes and cleans job listings, extracts skills and metadata with NLP, builds analytics and CV recommendations, and provides a RAG assistant that answers job-market questions from the indexed data. I worked across the Python data/NLP pipeline, the FastAPI backend, and React integration. The RAG flow retrieves the most relevant jobs or database aggregates, then uses a local LLM through Ollama to generate a grounded answer. If the LLM or vector index is unavailable, the system has deterministic fallbacks.”

Key system layers:

1. Data collection and cleaning
2. NLP enrichment
3. Embeddings and retrieval
4. FastAPI endpoints
5. React UI and streaming responses
6. Authentication and persistence

## 2. RAG in Simple Terms

RAG means **Retrieval-Augmented Generation**:

- **Retrieval:** find relevant source documents before answering.
- **Augmented:** insert those documents into the model prompt.
- **Generation:** ask the language model to create a natural-language answer using that evidence.

RAG does not require the model to memorize every project fact. It gives the model the relevant facts at query time, improves grounding, and makes new or updated postings available without retraining the model.

Interview answer:

> “We first convert enriched job documents into vectors, retrieve the closest matches for a user question, and pass the retrieved postings or SQL aggregates to the LLM as context. The model summarizes only that evidence. We also return source metadata and score the retrieval confidence.”

## 3. JobPulse RAG Data Flow

```text
Cleaned job postings
        |
        v
NLP extraction
- skills
- seniority
- employment type
- work mode
- experience
- education/certifications
        |
        v
One search document per job
(title, company, location, country, work mode,
 seniority, skills, and description)
        |
        v
Embedding model
        |
        v
Vector store + metadata
        |
User question --> embed question --> cosine similarity
                                        |
                                        v
                 top relevant jobs or market aggregates
                                        |
                                        v
             Ollama LLM generates grounded answer
                                        |
                              source links and scores
```

Main implementation files:

- [retriever.py](/home/wairagu/Desktop/Moringa/DSF-FT16/module 6/jobpulseKe/src/rag/retriever.py): public RAG interface for build, load, query, and context formatting
- [embeddings.py](/home/wairagu/Desktop/Moringa/DSF-FT16/module 6/jobpulseKe/src/rag/embeddings.py): embedding backends
- [vector_store.py](/home/wairagu/Desktop/Moringa/DSF-FT16/module 6/jobpulseKe/src/rag/vector_store.py): builds, persists, and searches vectors
- [assistant.py](/home/wairagu/Desktop/Moringa/DSF-FT16/module 6/jobpulseKe/src/rag/assistant.py): question detection, retrieval, generation, templates, and streaming
- [llm.py](/home/wairagu/Desktop/Moringa/DSF-FT16/module 6/jobpulseKe/src/rag/llm.py): local Ollama integration
- [rag.py](/home/wairagu/Desktop/Moringa/DSF-FT16/module 6/jobpulseKe/ui/jobpulse-backend/jobpulse-backend/app/api/rag.py): FastAPI RAG endpoints

## 4. Embeddings and Vector Search

An embedding converts text into a numeric vector. Similar meanings or keywords should have vectors that are close together.

JobPulse uses an automatic embedding strategy:

| Backend | Type | Use |
|---|---|---|
| `all-MiniLM-L6-v2` through sentence-transformers | Dense, semantic | Preferred local environment |
| Same `all-MiniLM-L6-v2` through ONNX Runtime | Dense, semantic | Docker/slim deployment |
| TF-IDF | Sparse, keyword-based | Offline fallback |

How `all-MiniLM-L6-v2` works at a high level:

- It is a pretrained sentence embedding model.
- It turns a job document or user query into a dense vector.
- Similar text should have similar vectors.

How TF-IDF works:

- It creates a vocabulary from the job documents.
- Important terms receive higher weights.
- Common English words are removed.
- It is a keyword-based fallback, not a full semantic model.

The vector store uses cosine similarity:

```text
similarity = dot(query_vector, document_vector)
             / (query_magnitude * document_magnitude)
```

The vectors are normalized, so similarity is implemented as a dot product. The store keeps the vectors and metadata together. It is a NumPy brute-force search for the current dataset size and can be replaced with FAISS or another vector database later.

Index files:

- `vectors.npy`: dense semantic vectors
- `vectors.npz`: sparse TF-IDF vectors
- `metadata.parquet`: job ID, title, company, location, country, skills, URL, and document text
- `embedder.pkl`: the embedder/model metadata needed to embed future queries consistently

Good interview explanation:

> “The retrieval code validates the query, embeds it with the same backend used to build the index, computes cosine similarity, filters low-score matches, and returns the top documents plus their metadata.”

## 5. Generation and Grounding

The assistant uses Ollama with `qwen2.5:0.5b` by default. It can be overridden through `RAG_MODEL`.

Generation is configured conservatively:

- Temperature: `0.3`
- Top-p: `0.85`
- Context: `2048` tokens
- Maximum generated output: `220` tokens
- Recent conversation: up to six messages

The LLM receives:

- A system instruction
- The user's question
- Retrieved job summaries
- Optional live SQL market aggregates
- Short conversation history

Market-intelligence questions are special:

- “What are the top skills in Kenya?”
- “Which roles are in demand in Nigeria?”

The API detects the country and whether the question is about skills or roles, queries the SQL database, counts available jobs and skill/job-title relationships, and supplies percentages. This avoids relying only on approximate nearest-neighbor retrieval for aggregate facts.

## 6. RAG Fallback Strategy

The system has several fallback levels:

1. Sentence-transformers is tried first.
2. ONNX is used in slim Docker environments.
3. TF-IDF is used if semantic embedding is unavailable.
4. Market questions can be answered from live SQL aggregates.
5. If the LLM is unavailable, deterministic templates compose the answer.
6. Greeting requests do not call the LLM.
7. Weak retrieval is marked as low confidence instead of being presented as a strong answer.

The result method indicates how it was answered:

- `hybrid`: retrieved evidence plus LLM generation
- `template`: deterministic grounded response
- `database`: SQL aggregate fallback

## 7. RAG API

Primary endpoints:

- `POST /api/rag/ask`: complete JSON answer
- `POST /api/rag/ask-stream`: Server-Sent Events token streaming
- `GET /api/rag/health`: index and Ollama status
- `POST /api/rag/clear-history`: stateless acknowledgment; history is not server-stored

Example request:

```json
{
  "question": "What skills do I need for remote Python developer jobs in Kenya?",
  "top_k": 5,
  "history": []
}
```

Example response shape:

```json
{
  "answer": "...",
  "confidence": "grounded",
  "sources": [
    {
      "job_id": "...",
      "title": "...",
      "company": "...",
      "url": "...",
      "score": 0.82
    }
  ],
  "method": "hybrid"
}
```

FastAPI/Pydantic handles validation such as:

- Question length
- `top_k` range
- Allowed conversation roles
- Response serialization
- Structured error responses

SSE sends incremental `token` events, a final `done` event with sources, and an end marker. This improves perceived latency by displaying output before generation finishes.

The browser sends conversation history per request. The server does not maintain a shared chat history, which avoids mixing users' conversations.

## 8. NLP in JobPulse

NLP means natural-language processing: using software to turn unstructured text, such as job descriptions and CVs, into structured information.

JobPulse uses NLP in two places:

1. Enriching job postings
2. Analyzing candidate CVs

### Job Posting NLP

[nlpv2.py](/home/wairagu/Desktop/Moringa/DSF-FT16/module 6/jobpulseKe/src/nlp/nlpv2.py) takes each cleaned job and creates:

- flattened skill list
- skill categories
- skill count
- years of experience
- education
- certifications
- seniority
- employment type
- work mode
- salary metadata
- remote eligibility
- `rag_document`

[skill_extractor.py](/home/wairagu/Desktop/Moringa/DSF-FT16/module 6/jobpulseKe/src/nlp/skill_extractor.py) uses a deterministic taxonomy and regex-based matching across 600+ skills and categories such as programming languages, frameworks, cloud, databases, AI/ML, DevOps, and data platforms.

[metadata_extractor.py](/home/wairagu/Desktop/Moringa/DSF-FT16/module 6/jobpulseKe/src/nlp/metadata_extractor.py) uses keyword and regex patterns to infer:

- seniority
- employment type
- work mode
- salary and currency
- remote eligibility

It prioritizes the title when inferring seniority because the title is usually more reliable than the description. It defaults unknown seniority to Mid-Level instead of returning an invalid or missing value.

Context-aware matching means the extractor is not limited to one giant keyword list. It uses boundaries and category-specific logic to reduce false positives, and also extracts skills from the title when the description is weak or missing.

### CV NLP

The CV pipeline:

1. Upload a PDF or DOCX file.
2. Extract text.
3. Run the shared job skill taxonomy against the text.
4. Normalize skill names.
5. Infer experience and education.
6. Extract certifications.
7. Compare the CV against available jobs.
8. Persist a CV analysis and calculate skill gaps.

The CV and job postings use the same skill taxonomy, which makes CV-to-job matching consistent.

## 9. Recommendation Matching

The recommender normalizes candidate and job skills, finds their set intersection, and calculates a skill coverage score:

```text
match_score = matched_required_skills / total_required_skills
```

It also identifies missing skills and combines that with job relevance, location, work mode, and seniority where relevant.

Good distinction:

- **Recommendation matching** is mainly set overlap and weighted scoring.
- **RAG retrieval** is nearest-neighbor search over embedded text.
- **The LLM** summarizes and explains evidence, but should not be the source of market counts.

## 10. FastAPI and REST API Concepts

The backend is a FastAPI application.

Important concepts:

- **Router:** groups endpoints by area: auth, jobs, CV, recommendations, RAG, dashboard.
- **Dependency injection:** `Depends(get_db)` supplies a database session; `Depends(get_current_user)` supplies authenticated user context.
- **Pydantic schemas:** validate request and response shapes.
- **SQLAlchemy:** maps database tables and executes queries.
- **HTTP status codes:** `200`, `201`, `202`, `400`, `401`, `403`, `404`, `422`, `500`, and `503`.
- **Swagger/OpenAPI:** `/docs` and `/redoc` document the API.
- **CORS:** controls which frontend origins may call the backend.

Authentication flow:

1. Frontend sends a Google ID credential.
2. Backend verifies it with Google's public keys.
3. Backend requires a verified email.
4. Backend creates or retrieves the user.
5. Backend issues JWT access and refresh tokens.
6. Protected endpoints verify the access token and resolve the current user.

Admin access is separately checked against an `ADMIN_EMAILS` allowlist.

Logout is stateless: the client discards its tokens. The code also notes that a server-side revocation list would be needed for immediate token invalidation.

## 11. Evaluation

The RAG evaluator uses:

- **Precision@k:** relevant results among the top k
- **Recall@k:** proportion of relevant items found
- **MRR:** reciprocal rank of the first relevant result

The project has automated test queries and labels a retrieved document relevant when expected keywords appear in its `rag_document`.

This is useful for retrieval quality, but it is not the only metric:

- A semantic answer may match the question even when exact keywords differ.
- Human/LLM judgment can evaluate grounding and helpfulness.
- Sources should be checked for unsupported claims.
- Hallucination rate and refusal behavior should also be measured.

For the RAG generation evaluation, the project checks whether answers contain required evidence terms and whether responses remain coherent and grounded.

## 12. Likely Interview Questions

### “What is RAG?”

> “RAG retrieves relevant documents and adds them to an LLM prompt so the answer is based on current, project-specific evidence rather than model memory.”

### “How is RAG different from fine-tuning?”

> “RAG changes what context the model receives. Fine-tuning changes model behavior or domain patterns by updating training weights. RAG is usually better for frequently changing facts and source citation.”

### “How did you decide between semantic embeddings and TF-IDF?”

> “Semantic embeddings capture meaning, while TF-IDF is a reliable offline keyword fallback. We used all-MiniLM-L6-v2 in local and ONNX environments and TF-IDF when those dependencies or model downloads are unavailable.”

### “Why did you build a custom vector store?”

> “At roughly ten thousand documents, a NumPy brute-force cosine search is small and fast. It avoided extra infrastructure and startup cost. If the corpus grows significantly, I would preserve the `JobPulseRAG` interface and replace the search implementation with FAISS or a managed vector database.”

### “How do you prevent hallucinations?”

> “I supply retrieved postings or SQL aggregates as evidence and return source metadata. The system has a low-confidence branch, template fallbacks, and database fallbacks. The answer can still be imperfect, so production improvements would include stronger citations and automated grounding checks.”

### “How do you handle stale or unavailable data?”

> “The assistant lazily loads or rebuilds an index, can fall back to TF-IDF, and can answer market aggregates directly from the database. It checks Ollama availability and template-falls-back instead of failing every response.”

### “What is cosine similarity?”

> “It measures the angle between two vectors. It ignores magnitude and is useful for comparing text embedding direction. A score close to 1 means very similar, while 0 means little or no similarity.”

### “What is the difference between REST and SSE?”

> “REST is used for normal request/response API calls such as job search and CV analysis. SSE is a one-way server-to-browser text stream used to push generated tokens progressively.”

### “Why Pydantic?”

> “It validates request values and serializes typed response models. It gives early, consistent errors and Swagger documentation.”

### “Why not send all jobs to the LLM?”

> “The prompt would exceed context limits and increase cost and latency. Retrieval selects only relevant evidence, making generation cheaper and more focused.”

### “How does a CV match a job?”

> “The CV text is parsed with the same skill extractor used for jobs, skills are normalized, and the intersection with required job skills is calculated. Missing skills and match percentage are returned.”

### “What NLP techniques did you use?”

> “The core extraction is deterministic NLP: regex, phrase matching, word-boundary handling, taxonomy mapping, normalization, and metadata classification. For semantic retrieval, I used transformer sentence embeddings. The LLM handles answer generation rather than factual extraction.”

## 13. Challenges Worth Mentioning

Be ready with a concrete answer:

- **Challenge:** local RAG deployment memory and startup cost
- **Action:** prebuilt the index, used ONNX in slim images, batched query-time encoding
- **Result:** semantic parity while avoiding large Torch dependencies

- **Challenge:** LLM may be unavailable
- **Action:** Ollama probing and retries, plus grounded template/database fallbacks
- **Result:** assistant remains usable even if the model is down

- **Challenge:** schema and text quality differences
- **Action:** cleaned and normalized records, used title plus description, and built a fixed `rag_document` format
- **Result:** more consistent extraction and retrieval

- **Challenge:** follow-up questions lose context
- **Action:** browser sends recent turns and the assistant combines a short elliptical question with the previous user question
- **Result:** follow-up queries can be contextualized

## 14. Weaknesses and Future Improvements

Good interview candidates mention improvements proactively:

- Add reranking after initial vector retrieval.
- Replace keyword-only relevance evaluation with manually labeled or human-reviewed relevance sets.
- Add citations at the job level and enforce no-answer behavior for insufficient evidence.
- Add chunking and metadata filters for larger corpora.
- Add server-side conversation storage with access control if needed.
- Add Redis caching for expensive retrieval/LLM paths.
- Add a managed vector database for large-scale growth.
- Add tracing and latency/error monitoring.
- Add stronger grounding metrics and hallucination evaluation.

Do not claim these are already implemented unless explicitly described in the project.
