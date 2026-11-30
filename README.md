# TriageBot

LLM agent that triages GitHub issues: it classifies each new issue, retrieves relevant code from the repository, and posts a labeled, helpful comment.

> **Status: in development.** The pipeline works with real GitHub: a new issue is verified, saved, queued and answered with one comment. That comment is a fixed placeholder. The agent is not built yet, so nothing is classified or labelled. See [PROGRESS.md](PROGRESS.md) for what is done.

## Problem

Maintainers of active repositories spend time sorting issues: labeling them, spotting duplicates and spam, and pointing reporters to the right files. TriageBot automates the first pass and logs every decision so its quality can be measured.

## Working now

- GitHub webhooks with HMAC signature verification and idempotent handling
- Redis queue so the webhook responds quickly, with an asynchronous worker
- GitHub App authentication, with cached installation tokens
- One comment per run: a hidden marker prevents repeats after a retry
- Time limit, retry with backoff for temporary errors, and a fallback comment
- Runs and their outcome stored in Postgres, with database migrations
- Dry-run mode that logs a comment without posting it

## Planned features

- LangGraph agent: classify, retrieve, decide, act
- Tools: `search_code`, `get_issue_history`, `post_comment_and_labels`
- Step limit for the agent
- Tool calls, tokens, cost and latency logged for every run
- Eval harness with a hand-labeled dataset

## Planned architecture

```
GitHub webhook
  -> FastAPI /webhook (verify signature, dedupe by delivery ID)
  -> Redis queue
  -> Worker
       -> LangGraph agent: classify -> retrieve -> decide -> act
       -> GitHub API (labels, comment)
       -> Postgres (runs, tool_calls, cost, latency, outcome)
```

More detail: [docs/architecture.md](docs/architecture.md).

## Tech stack

| Area | Choice |
| --- | --- |
| Language | Python 3.11 or newer (developed on 3.12) |
| Web | FastAPI, Uvicorn |
| Queue | Redis, arq |
| Agent | LangGraph |
| LLM | Google Gemini via the google-genai SDK (provisional) |
| Embeddings | Not chosen yet |
| Database | Postgres with pgvector, SQLAlchemy, Alembic |
| Evaluation | scikit-learn |
| Tests and lint | pytest, Ruff |

## Local setup

Requires Python 3.11 or newer and Docker. Run these from the project root on Linux or macOS. On Windows, activate with `.\.venv\Scripts\Activate.ps1` and copy the file with `Copy-Item`.

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

Create your local settings file (never commit `.env`):

```bash
cp .env.example .env
```

Generate a webhook secret and put it in `GITHUB_WEBHOOK_SECRET` in `.env`. The app will not start with the `change-me` placeholder.

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Start Postgres (with pgvector) and Redis:

```bash
docker compose up -d
```

Create the database tables:

```bash
alembic upgrade head
```

Start the app:

```bash
uvicorn app.main:app --reload
```

It listens on `http://localhost:8000`. `GET /health` returns `{"status":"ok"}`, and `/docs` lists the routes.

Run the tests:

```bash
pytest
```

## Connect a GitHub App

1. In GitHub, go to Settings, Developer settings, GitHub Apps, and create a new app.
2. Under **Webhook**, tick **Active**. Set the URL to your public address followed by `/webhook`, and the secret to the value of `GITHUB_WEBHOOK_SECRET`.
3. Under **Repository permissions**, set **Issues** to read and write, and **Contents** to read-only.
4. Under **Subscribe to events**, tick **Issues**. If this section is missing, check that **Active** is ticked.
5. Generate a private key. Save the `.pem` file outside this repository and make it readable only by you (`chmod 600`).
6. Install the app on a test repository only.
7. In `.env`, set `GITHUB_APP_ID` and `GITHUB_PRIVATE_KEY_PATH`.

## Run the bot locally

Use three terminals. Start the web app:

```bash
uvicorn app.main:app --port 8000
```

Start the worker:

```bash
arq worker.main.WorkerSettings
```

Open a tunnel so GitHub can reach your machine. This example uses [ngrok](https://ngrok.com/), installed separately:

```bash
ngrok http 8000
```

`DRY_RUN=true` logs what would be posted and posts nothing. Set it to `false` to post real comments. Restart the web app and the worker after changing `.env`. Stop the tunnel when you finish.

## Project structure

```
triagebot/
  app/                  FastAPI service
    main.py             application entry point
    security.py         webhook HMAC signature verification
    idempotency.py      duplicate-delivery detection
    schemas.py          request and response models
    routes/             webhook and health endpoints (runs is planned)
  worker/               queue consumer
    main.py             worker entry point
    jobs.py             job handlers, retry policy
    fallback.py         fallback comment on failure
  common/               shared by app, worker, agent and retrieval
    config.py           settings from environment variables
    logging.py          logging setup
    github_client.py    GitHub App auth and API calls
    queue.py            Redis connection and enqueue
  agent/                LangGraph agent
    graph.py            graph wiring
    state.py            graph state
    schemas.py          structured LLM outputs
    llm.py              LLM client, token and cost tracking
    limits.py           step limit and timeout
    nodes/              classify, retrieve, decide, act
    tools/              search_code, get_issue_history, post_comment_and_labels
    prompts/            prompt files
  retrieval/            clone, chunk, embed, index, search
  db/                   models, session, queries, migrations
  evals/                data collection, runner, scorers, ablation
    dataset/            dev and held-out test sets
    results/            evaluation outputs
  scripts/              command-line helpers (index a repository)
  tests/                tests and fixtures
  docs/                 architecture, decisions, evaluation, API, bugs
  Dockerfile            (empty placeholder)
  docker-compose.yml    local Postgres and Redis
  alembic.ini           database migration settings
  pyproject.toml        pytest and Ruff settings
  .env.example          environment variable template
  requirements.txt      pinned dependencies
  IMPLEMENTATION.md     step-by-step build guide
  PROGRESS.md           build progress
```

## Documentation

- [Implementation guide](IMPLEMENTATION.md)
- [Architecture](docs/architecture.md)
- [Design decisions](docs/decisions.md)
- [Evaluation](docs/evaluation.md)
- [API reference](docs/api.md)
- [Bug log](docs/bugs.md)

## Results

No agent results yet. The webhook response time is recorded in [docs/architecture.md](docs/architecture.md). Numbers are added only after they have been measured.

## License

See [LICENSE](LICENSE).
