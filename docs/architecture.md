# Architecture

Current architecture (Steps 1–5 implemented).

## Request flow

1. GitHub sends a webhook when an issue or PR is opened.
2. `/webhook` verifies the HMAC signature in constant time; invalid requests get a 401.
3. The delivery ID is stored under a unique constraint; duplicates return 200 and do nothing.
4. A job is pushed to Redis and the request returns.
5. The worker pulls the job and starts an agent run.
6. The agent runs classify, retrieve, decide, act.
7. Act posts labels and a comment through the GitHub API.
8. The run, tool calls, tokens, cost, latency and outcome are written to Postgres.
9. On error, timeout or step limit, a fallback comment is posted and the failure recorded.

## Components

### Webhook service

#### Response time

Measured on 2026-11-29, code as of commit `ae51b76`.

| Median | p95 | Max |
| --- | --- | --- |
| 5.7 ms | 8.1 ms | 9.7 ms |

How it was measured:

- 50 signed `issues` / `opened` requests, each with a new delivery ID, so every one saved a run and queued a job.
- Sent one at a time to `POST /webhook` on one local Uvicorn server.
- Postgres and Redis in Docker on the same machine.

Limits: these are local figures with no tunnel, internet delay or concurrent load. GitHub expects a response within 10 seconds.

### Queue and worker

To be written.

### Agent graph

| Node | Purpose | Output |
| --- | --- | --- |
| classify | Label the issue | Category and confidence |
| retrieve | Find relevant code and past issues | Top-k chunks with file paths |
| decide | Choose an action | Action plan |
| act | Post labels and comment | GitHub API result |

Limits: `recursion_limit=agent_max_steps` (default `10`), worker `agent_timeout_s` (default `120s`), `MAX_COMMENT_CHARS=2000`, `@mentions` neutralized, and `files` filtered to paths actually returned by retrieval. Spam skips `retrieve`.

### Retrieval

1. **Clone** (`retrieval/cloner.py`): shallow-clones a public `owner/name` repository into a temporary folder (no shell, optional `commit_sha`).
2. **Chunk** (`retrieval/chunker.py`): splits indexable text files into 60-line windows with 10-line overlap, skipping binaries, lock files, symlinks, ignored folders, and files over 200 KB.
3. **Embed** (`retrieval/embedder.py`): batches chunks in `types.Content` objects (capped at 20,000 chars) via `gemini-embedding-2` (`768` dimensions).
4. **Index** (`retrieval/indexer.py`): deletes old `chunks` rows for the repository and inserts the new `Chunk` rows in one transaction.
5. **Search** (`retrieval/search.py`): embeds the query and orders `chunks` by cosine distance, excluding `tests/%`, `docs/%`, and `%.md` (`EXCLUDED_PATHS`).

### Database schema

| Table | Key columns |
| --- | --- |
| runs | id, repo, issue_number, delivery_id (unique), status, category, tokens, cost, latency_ms, created_at |
| tool_calls | id, run_id, tool, input, output, success, latency_ms |
| chunks | id, repo, path, content, embedding |
