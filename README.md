# TriageBot

A GitHub App that triages new issues. It classifies each one, searches the repository for related code, adds a label and, when useful, posts a short comment.

> **Status:** works locally against real GitHub, and the classifier has been evaluated. It runs with Docker Compose. It is not deployed online. See [PROGRESS.md](PROGRESS.md).

## Problem

Maintainers of active repositories spend time sorting issues: labelling them, spotting duplicates and spam, and pointing reporters to the right files. TriageBot automates the first pass and records what it did, so its quality can be measured.

## Demo

![A new GitHub issue gets a `bug` label and a reply from TriageBot](docs/demo.gif)

A real run against a demo repository. The wait for the bot is cut from the recording.

## Results

Classification into `bug`, `feature`, `question`, `docs` or `spam`, measured on 56 held-out issues from `pallets/click`, `pallets/flask` and `psf/requests`, using `gemini-3.5-flash-lite`:

| Measure | Result |
| --- | --- |
| Accuracy | 89.3% (50 / 56) |
| Macro F1 | 0.83 |
| Baseline: always answer `bug` | 62.5% accuracy |

`spam` was strongest (8 of 8) and `feature` weakest (4 of 7). `question` is not scored: there was only one example.

Read these with care. The test set is small, and an AI assistant corrected about a quarter of the labels. Against the labels from before those corrections, test accuracy is 83.9%. Method, prompt comparison and every wrong answer: [docs/evaluation.md](docs/evaluation.md).

## How it works

```
GitHub webhook
  -> FastAPI /webhook   verify signature, ignore repeat deliveries, save the run
  -> Redis queue        so GitHub gets a fast reply
  -> arq worker
       -> LangGraph agent
            classify    Gemini picks one category
            retrieve    similar code (pgvector) and past issues; skipped for spam
            decide      label only, ask for more information, or point to files
            act         add the label and at most one comment
       -> Postgres      runs, tool calls, tokens, latency, outcome
```

The graph's code decides which tools run (`search_code`, `get_issue_history`, `post_comment_and_labels`). The model does not choose them.

## Safety and reliability

- Webhooks are checked with an HMAC signature, and a repeated delivery is handled once.
- Issue text is untrusted: it is wrapped in tags that the prompts treat as data, and `@mentions` in the bot's comment are broken so nobody is pinged.
- A hidden marker stops a retry from commenting twice.
- Temporary errors are retried with backoff. A time limit and a step limit stop runaway runs, and a fallback comment is posted on failure.
- Dry-run mode, on by default, logs what would be posted and posts nothing.
- `GET /runs` and `GET /runs/{id}` need a bearer token.

## Limitations

- A repository must be indexed by hand before code search finds anything, and the index is not updated automatically.
- Retrieval quality has not been measured.
- Search skips the top-level `tests/` and `docs/` folders and Markdown files.
- The model's list of files is checked against the search results, but file names written inside its comment text are not.
- Cost is recorded only for models listed in the price table in `agent/llm.py`.

## Tech stack

| Area | Choice |
| --- | --- |
| Language | Python 3.11 or newer (developed on 3.12) |
| Web | FastAPI, Uvicorn |
| Queue | Redis, arq |
| Agent | LangGraph |
| LLM | Google Gemini (`google-genai`) |
| Embeddings | `gemini-embedding-2`, 768 dimensions |
| Database | PostgreSQL with pgvector, SQLAlchemy 2 (async), Alembic |
| Tests and lint | pytest, Ruff |

## Local setup

Requires Python 3.11 or newer, Docker and Git. Run these from the project root on Linux or macOS. On Windows, activate with `.\.venv\Scripts\Activate.ps1` and copy the file with `Copy-Item`.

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

Generate a webhook secret and put it in `GITHUB_WEBHOOK_SECRET` in `.env`. The app will not start with the `change-me` placeholder. Set `GEMINI_API_KEY` and `LLM_MODEL` too.

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Start Postgres (with pgvector) and Redis:

```bash
docker compose up -d postgres redis
```

Create the database tables:

```bash
alembic upgrade head
```

Run the tests. They use fakes, so they need no API key or running services:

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

Index the repository the app is installed on, so the bot can search its code:

```bash
python -m scripts.index_repo owner/name
```

Then use three terminals. Start the web app:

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

`DRY_RUN=true` posts nothing. Set it to `false` to post real labels and comments. Restart the web app and the worker after changing `.env`. Stop the tunnel when you finish.

## Run everything with Docker

Instead of starting the web app and worker yourself, Compose can run all four services. Fill in `.env` first, and set `GITHUB_PRIVATE_KEY_PATH` to the full path of your key. The containers read it from there.

```bash
docker compose build
```

```bash
docker compose run --rm api alembic upgrade head
```

```bash
docker compose up -d
```

Index a repository from inside Docker:

```bash
docker compose run --rm api python -m scripts.index_repo owner/name
```

Watch the logs with `docker compose logs -f api worker`, and stop everything with `docker compose down`. You still need a tunnel for GitHub to reach your machine.

## Run the evaluation

This makes one Gemini call per issue:

```bash
python -m evals.runner --split dev
```

Use `--limit 5` for a cheap trial. Results are saved in `evals/results/`.

## Project structure

```
triagebot/
  app/            FastAPI service: webhook, health and runs endpoints
  worker/         queue consumer, retry policy, fallback comment
  agent/          LangGraph graph, nodes, tools, prompts, limits
  retrieval/      clone, chunk, embed, index, search
  common/         settings, logging, GitHub client, queue
  db/             models, session, queries, migrations
  evals/          collect, label, split, run and score
    dataset/      labelled issues, dev and test sets
    results/      saved evaluation runs
  scripts/        index a repository
  tests/          tests
  docs/           architecture, decisions, evaluation, API, bugs
```

## Documentation

- [Evaluation](docs/evaluation.md)
- [Architecture](docs/architecture.md)
- [Design decisions](docs/decisions.md)
- [API reference](docs/api.md)
- [Bug log](docs/bugs.md)
- [Implementation guide](IMPLEMENTATION.md)

## License

See [LICENSE](LICENSE).
