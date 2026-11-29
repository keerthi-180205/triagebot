# Progress

Last updated: 2026-11-29

## Current stage

Steps 1 (Foundation) and 2 (Webhook service) are complete. Next: Step 3 (Worker and GitHub).

The web app verifies webhooks, saves a run and queues a job. Nothing processes the queued jobs yet.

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
- [ ] GitHub App and client
- [ ] Worker with retry and backoff
- [ ] Fallback comment

### 4. Retrieval
- [ ] Clone and chunk
- [ ] Embed and index
- [ ] Search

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
| Embedding model | Not chosen; no embedding library installed |
| Chunking strategy | Not chosen |
| Vector index type | Not chosen |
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
