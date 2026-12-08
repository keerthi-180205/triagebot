# Bug log

For each bug: date, symptom, root cause, fix.

## 2026-11-27: dependencies would not install

- **Symptom:** `pip install -r requirements.txt` failed with `ResolutionImpossible`.
- **Root cause:** `google-genai==3.6.1` needs `tenacity<9.2.0`, but `tenacity==9.2.1` was pinned.
- **Fix:** removed the `tenacity` pin. Nothing in the project imports it directly.

## 2026-11-27: models failed to import

- **Symptom:** `MappedAnnotationError` when importing `db/models.py`.
- **Root cause:** SQL types were used inside `Mapped[...]`, such as `Mapped[DateTime]`. It needs a Python type.
- **Fix:** `Mapped[datetime]` with `mapped_column(DateTime(timezone=True))`.

## 2026-11-27: Alembic crashed on startup

- **Symptom:** `AttributeError: 'NoneType' object has no attribute 'config_file_name'`.
- **Root cause:** `config = context.config.set_main_option(...)`. The method returns `None`, so `config` became `None`.
- **Fix:** assign `config = context.config` first, then call `config.set_main_option(...)` on its own line.

## 2026-11-27: connection to Postgres refused

- **Symptom:** `ConnectionRefusedError` on `127.0.0.1:5434` when running Alembic.
- **Root cause:** the Postgres and Redis containers had stopped.
- **Fix:** `docker compose up -d`, then check health with `docker compose ps`.

## 2026-11-28: issues without a description were rejected

- **Symptom:** a payload with `"body": null` failed validation. Found by testing the model.
- **Root cause:** `Issue.body` was typed `str`.
- **Fix:** `str | None`.

## 2026-11-27: misspelled run status

- **Symptom:** found in review, in `db/models.py` and later in `app/idempotency.py`. A run saved with the wrong status would never be queued again.
- **Root cause:** `"recieved"` was typed instead of `"received"`.
- **Fix:** corrected the spelling. A shared constant or enum would prevent this.

## 2026-11-28: webhook did not enforce the signature

- **Symptom:** found in review before the route was finished. Unsigned requests would have been accepted.
- **Root cause:** `verify_signature(...)` was called but its result was ignored.
- **Fix:** return 401 when it is `False`. Covered by `test_bad_signature_gets_401`.

## 2026-11-28: webhook never queued the job

- **Symptom:** found in review. No run would have been saved or queued.
- **Root cause:** `accept_delivery(...)` was called without `await`.
- **Fix:** added `await`. The same mistake later appeared in a test as `DID NOT RAISE ConnectionError`.

## 2026-11-29: app did not start

- **Symptom:** `NameError: name 'settings' is not defined` in `app/main.py`.
- **Root cause:** the Redis pool was created outside `lifespan`, where the local variable `settings` does not exist, and without `await`.
- **Fix:** create the pool inside `lifespan` with `await`, and close it on shutdown.

## 2026-11-29: runs stayed `received` after being queued

- **Symptom:** four tests failed with `assert 'received' == 'queued'`. No error was raised by the code itself.
- **Root cause:** `only_if="recieved"` in `app/idempotency.py`. The update matched no row. The same misspelling had happened before.
- **Fix:** corrected the spelling. Defining the statuses once, for example as an enum, would prevent it.

## 2026-11-29: comments were never posted

- **Symptom:** with dry-run off, `add_comment` sent no request and raised no error. Found by testing with a fake GitHub.
- **Root cause:** `return` was indented outside the `if self.dry_run:` block, so the function always stopped there.
- **Fix:** indented `return` inside the block and added the request. Checked in both modes.

## 2026-11-30: the worker could not start

- **Symptom:** `ImportError: cannot import name 'settings' from partially initialized module 'worker.main'`.
- **Root cause:** a circular import. `worker/jobs.py` imported from `worker/main.py`, which imports `jobs.py`. The line was most likely added by editor auto-import.
- **Fix:** removed the import. The job reads settings with `get_settings()`.

## 2026-11-30: webhook deliveries rejected with 401

- **Symptom:** GitHub's `ping` delivery got `401 Unauthorized`. A locally signed request to the same app got 200.
- **Root cause:** the webhook secret saved in the GitHub App did not match `.env`.
- **Fix:** pasted the value from `.env` again and redelivered the ping, which returned 200.

## 2026-11-30: no way to subscribe to issue events

- **Symptom:** the "Subscribe to events" section was missing from the app's "Permissions & events" page, and the app had no subscribed events.
- **Root cause:** the app was registered with the webhook "Active" box unticked.
- **Fix:** ticked "Active", then subscribed to the Issues event.

## 2026-11-30: a timed-out run had an empty error

- **Symptom:** forcing a timeout posted the fallback comment, but the run's `error` column was empty.
- **Root cause:** `str(TimeoutError())` is an empty string.
- **Fix:** store `repr(error)`, which keeps the error type.

## 2026-12-03: Alembic `chunks` migration failed with `NameError`

- **Symptom:** `alembic upgrade head` failed with `NameError: name 'pgvector' is not defined`.
- **Root cause:** `alembic revision --autogenerate` emitted `pgvector.sqlalchemy.vector.VECTOR(dim=768)` without adding `import pgvector.sqlalchemy` or creating the `vector` extension.
- **Fix:** added `import pgvector.sqlalchemy` at the top of the migration and `op.execute("CREATE EXTENSION IF NOT EXISTS vector")` as the first line of `upgrade()`.

## 2026-12-06: `classify` timed out on `gemini-3.8-flash`

- **Symptom:** run 85 (issue `#5`) ended in `fallback` with `TimeoutError()` and `0` rows in `tool_calls`.
- **Root cause:** `gemini-3.8-flash` hung waiting for response headers past the 120s timeout (confirmed with a direct 15s test call).
- **Fix:** switched `LLM_MODEL` in `.env` to `gemini-3.5-flash-lite`, which responded in 1.33s; issue `#6` succeeded end-to-end.

## 2026-12-07: tool calls of failed runs were lost

- **Symptom:** a run that fell back had no rows in `tool_calls`, not even for tools that had succeeded. Found by reading the code, then reproduced on Postgres with a tool error, a database error and a timeout. A tool success rate would have looked like 100%.
- **Root cause:** each record was only added to the session. The single `commit` came after a successful run.
- **Fix:** commit each record at once. A failed or timed-out call is rolled back first, then recorded. Checked again on all three cases, with two tests added.

## 2026-12-08: the new issue was returned as a past issue

- **Symptom:** triaging `triagebot-demo` issue `#7`, `get_issue_history` returned `#7` itself, with `created_before` empty. Found by reading the run's `tool_calls`.
- **Root cause:** the webhook saved only the title and body, so the worker never had the issue's date and searched all issues. Tests passed because they put `created_at` into the state by hand.
- **Fix:** save `created_at` in the webhook, and drop the current issue number from the results. Two tests added.

## 2026-12-08: a busy Gemini was not retried

- **Symptom:** `triagebot-demo` issue `#8` got the fallback comment after a single `503 UNAVAILABLE` from Gemini.
- **Root cause:** the worker retries only `TransientError`, which just the GitHub client raised. Gemini failures were plain errors.
- **Fix:** Gemini calls that fail with 429 or a 5xx server code now raise a `TransientError` too. The worker retries them, and posts the fallback only after the last try.
