# Design decisions

Format: Decision, Alternatives, Why, Tradeoff. Write "Why" from what was actually experienced while building.

## Planned decisions to confirm during the build

- Postgres with pgvector for retrieval
- Structured output for classification
- Step limit, timeout and fallback comment

## Entries

### Gemini as the LLM provider (provisional)

- **Alternatives:** Anthropic SDK (the original plan).
- **Why:** I already use Gemini, and the same provider offers embeddings for step 4.
- **Tradeoff:** the LLM example in the implementation guide no longer applies. Quality and cost are not measured yet.

### Queue and worker instead of processing in the request

- **Alternatives:** run the agent inside the webhook request.
- **Why:** GitHub expects a response within 10 seconds, and agent work can take longer. Redis with arq holds the job.
- **Tradeoff:** two processes and Redis to run. The worker is not built yet.

### Idempotency by a unique delivery ID

- **Alternatives:** look for the row first, then insert it.
- **Why:** the database enforces it with `ON CONFLICT DO NOTHING`. Five simultaneous copies of one delivery created one run and one job.
- **Tradeoff:** redelivering a run that is past `received` does nothing, so a failed run cannot be retried this way.

### Commit the run before queuing the job

- **Alternatives:** queue first, or ignore every repeated delivery.
- **Why:** the run survives a Redis failure. It stays `received`, so a redelivery queues it, and a worker never sees a job without a saved run.
- **Tradeoff:** two commits per delivery. In step 3, setting `queued` must not overwrite a status the worker has already changed.

### Fail at startup on missing or unsafe settings

- **Alternatives:** give every setting a default.
- **Why:** `DATABASE_URL` and the webhook secret are required, and the `change-me` placeholder is rejected, because a guessable secret lets anyone sign requests.
- **Tradeoff:** `.env` must be edited before the app will start.

### Exact decimals for cost

- **Alternatives:** a floating-point column.
- **Why:** `NUMERIC(12, 6)` stores money exactly and keeps six decimal places for small per-call costs.
- **Tradeoff:** Python code must use `Decimal`.

### Embedding model: gemini-embedding-2 with 768 dimensions

- **Alternatives:** a local sentence-transformers model, or 1536/3072 dimensions.
- **Why:** it uses the same Gemini key as the planned agent, so there is no second provider. 768 is one of the recommended sizes, takes less storage than the larger ones and is under pgvector's 2,000-dimension limit for vector indexes.
- **Tradeoff:** code is sent to Google, and the free tier has limits. Search quality at this size is not measured yet.

### Chunking strategy: 60-line windows with 10-line overlap

- **Alternatives:** AST/function-based splitting or fixed character chunks.
- **Why:** line windows are simple, language-agnostic, and keep exact `start_line` and `end_line` numbers for pointing to code. A 10-line overlap avoids losing context at boundaries.
- **Tradeoff:** a file with very long lines can exceed the embedder's 8,192-token limit, so `embedder.py` caps each input at 20,000 characters.

### Exclude tests and docs from retrieval search (`EXCLUDED_PATHS`)

- **Alternatives:** return all indexed chunks and let the agent filter them.
- **Why:** test files and markdown docs (`tests/%`, `docs/%`, `%.md`) describe the code and ranked above the actual source files in test searches.
- **Tradeoff:** if an issue is specifically about a test or doc file, vector search will not surface it.

### Fixed-order LangGraph workflow instead of free-form tool calling

- **Alternatives:** let the model choose when and how many times to call tools in a loop.
- **Why:** calling `classify` → `retrieve` → `decide` → `act` in code is predictable, easier to test, and keeps GitHub posting under strict code control (`filter_valid_files`, `neutralize_mentions`, `cap_comment`).
- **Tradeoff:** the model cannot issue follow-up search queries if the first retrieval misses.
