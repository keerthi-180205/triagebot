# Progress

Last updated: 2026-12-03

## Current stage

Steps 1 (Foundation), 2 (Webhook service), 3 (Worker and GitHub), and 4 (Retrieval) code and unit tests are written. Next: run the live `scripts.index_repo` + 10-query check, then start Step 5 (Agent).

Opening an issue in a repository with the app installed gets one comment from the bot. The comment is a fixed placeholder: there is no AI yet.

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
- [ ] State and structured outputs
- [ ] classify, retrieve, decide, act nodes
- [ ] Tools and prompts
- [ ] Step limit and timeout
- [ ] Run, tool call, token, cost and latency logging
- [ ] `/runs` endpoints

### 6. Evaluation
- [ ] Collect issues
- [ ] Label by hand (developer)
- [ ] Dev / held-out test split
- [ ] Runner and scorers
- [ ] Ablation and error analysis

### 7. Ship
- [ ] Dockerfile
- [ ] Deploy, demo repository, demo video or GIF
- [ ] Final README with measured results

## Open decisions

| Decision | Current state |
| --- | --- |
| LLM provider and model | Gemini (`google-genai`, default `gemini-3.8-flash`) installed as a provisional choice |
| Embedding model | `gemini-embedding-2` (768 dimensions via `google-genai`) |
| Chunking strategy | 60-line windows with 10-line overlap (`retrieval/chunker.py`) |
| Vector index type | Exact cosine search (no index yet; HNSW later if needed) |
| Issue categories | bug, feature, question, docs, spam (to confirm) |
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
