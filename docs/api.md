# API reference

All endpoints are implemented.

| Method | Path | Purpose | Auth |
| --- | --- | --- | --- |
| POST | /webhook | Receive GitHub events | HMAC signature header `X-Hub-Signature-256` |
| GET | /health | Liveness check | None |
| GET | /runs | List recent runs | `Authorization: Bearer <RUNS_API_TOKEN>` |
| GET | /runs/{id} | Run details with tool calls | `Authorization: Bearer <RUNS_API_TOKEN>` |
