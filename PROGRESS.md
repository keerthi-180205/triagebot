# Progress

Last updated: 2026-12-08

## Current stage

Steps 1 (Foundation), 2 (Webhook service), 3 (Worker and GitHub), 4 (Retrieval), and 5 (Agent) are complete. Step 6 (Evaluation) is done for classification: see [docs/evaluation.md](docs/evaluation.md). Retrieval is not measured. Step 7 (Ship) is done except deploying online.

Opening an issue in a repository with the app installed runs the LangGraph agent (`classify` → `retrieve` → `decide` → `act`), applies a category label and comment, and logs `tool_calls`, tokens, and latency to PostgreSQL.

## Done

- ✅ Python virtual environment (`.venv`, Python 3.12.3; the project targets 3.11)
- ✅ `requirements.txt` with pinned versions, installed (`pip check` clean)
- ✅ Project skeleton (empty files)
- ✅ README, PROGRESS and docs outlines
- ✅ [Implementation guide](IMPLEMENTATION.md)

## Roadmap

Proposed build order. Adjust as we go. Each section matches the step with the same number in [IMPLEMENTATION.md](IMPLEMENTATION.md).

### 1. Foundation
- ✅ `pyproject.toml` (pytest and Ruff settings)
- ✅ Ignore private keys (`*.pem`)
- ✅ `.env.example`
- ✅ Logging (`common/logging.py`)
- ✅ Settings (`common/config.py`)
- ✅ Docker Compose for Postgres (pgvector) and Redis
- ✅ Database models (`db/models.py`)
- ✅ Database session and first migration

### 2. Webhook service
- ✅ `/health`
- ✅ Signature verification
- ✅ `/webhook` with dedupe by delivery ID
- ✅ Enqueue job
- ✅ Tests (18 passing)

### 3. Worker and GitHub
- ✅ GitHub App and client
- ✅ Worker with retry and backoff
- ✅ Fallback comment
- ✅ Tests (24 passing in total)
- ✅ Tested against real GitHub

### 4. Retrieval
- ✅ Clone and chunk
- ✅ Embed and index
- ✅ Search

### 5. Agent
- ✅ State and structured outputs
- ✅ classify, retrieve, decide, act nodes
- ✅ Tools and prompts
- ✅ Step limit and timeout
- ✅ Run, tool call, token, cost and latency logging
- ✅ `/runs` endpoints

### 6. Evaluation
- ✅ Collect issues
- ✅ Label (by hand, then corrected with AI review)
- ✅ Dev / held-out test split
- ✅ Runner and scorers
- ✅ Prompt comparison and error analysis
- [ ] Retrieval hit rate@5

### 7. Ship
- ✅ Dockerfile and Compose services for the web app and worker
- ✅ Demo repository and demo GIF
- [ ] Deploy online (optional)
- ✅ README with measured results (revisit after shipping)

## Open decisions

| Decision | Current state |
| --- | --- |
| LLM provider and model | Gemini (`google-genai`, tested live with `gemini-3.5-flash-lite`) |
| Embedding model | `gemini-embedding-2` (768 dimensions via `google-genai`) |
| Chunking strategy | 60-line windows with 10-line overlap (`retrieval/chunker.py`) |
| Vector index type | Exact cosine search (no index yet; HNSW later if needed) |
| Issue categories | `bug`, `feature`, `question`, `docs`, `spam` |
| Queue library | arq, in use since Step 2 (to confirm) |

## Log

- 2026-11-27: Environment, dependencies and skeleton created.
- 2026-11-27: Implementation guide written.
- 2026-11-27: Step 1 setup files and logging added.
- 2026-11-27: Switched the LLM SDK from Anthropic to Gemini (`google-genai`).
- 2026-11-27: Step 1 complete: settings, models, session and first migration.
- 2026-11-27: Step 2 started: app, health check and signature verification.
- 2026-11-28: Webhook payload models, run queries, queue, idempotency and webhook route.
- 2026-11-29: Step 2 complete: end-to-end check passed (same delivery twice gave one run and one job), response time recorded, tests added.
- 2026-11-29: Step 3 started: worker, GitHub App client and one comment per run.
- 2026-11-30: Step 3 complete: retries, fallback and tests. On a real demo repository a new issue got exactly one comment, redelivering it added none, and a forced timeout posted the fallback comment.
- 2026-12-03: Step 4 retrieval built: `embedder.py`, `Chunk` model and `chunks` migration, `indexer.py`, `search.py`, `scripts/index_repo.py`, and unit tests in `tests/test_retrieval.py`.
- 2026-12-06: Step 5 complete: agent schemas/state/limits/prompts/tools/nodes/graph, worker logging, `/runs` endpoints, 38 tests passing, and live test on `keerthi-180205/triagebot-demo#6` succeeded (`bug` label + comment, 3 `tool_calls`, 6,810 ms).
- 2026-12-08: Classification evaluated: 114 labelled issues, 89.3% accuracy and 0.83 macro F1 on 56 held-out issues. Details and limits in `docs/evaluation.md`.
- 2026-12-08: Web app and worker run in Docker. A live test labelled a demo issue; it also showed two bugs (the issue returned as its own past issue, and no retry when Gemini was busy), both fixed.
