# Plan 001: Technical design

Implements [spec.md](spec.md). Principles: [../constitution.md](../constitution.md).

## Architecture
```
Browser (Jinja screens) ─┐
API clients (/api, /docs)┼─> FastAPI app
                         │     ├─ web.py / api.py         thin HTTP layer, no business rules
                         │     ├─ workflow.py             upload, approve, reject, all permission checks
                         │     ├─ checking.py             background: extraction -> rules -> findings
                         │     │    ├─ extraction/gemini.py   HTTP call to Gemini, retries, schema validation
                         │     │    └─ rules.py              one function per rule
                         │     ├─ audit.py                hash-chained events, verification
                         │     └─ notify.py               "your turn" emails via Resend, never blocking
                         └─> Postgres (Supabase) / SQLite for tests
```
Layers: HTTP (api/web) -> services (workflow, checking, audit) -> data (SQLAlchemy models). Services never import FastAPI, so they are testable directly and the same functions serve both API and screens.

## Stack
| Concern | Choice | Alternatives considered |
|---|---|---|
| Language/framework | Python 3.12, FastAPI | Django, Node/Express |
| Data | SQLAlchemy 2 ORM, Postgres 16 (Supabase), SQLite for tests | MongoDB, raw SQL |
| Migrations | Alembic, run on every start | create_all at startup (v1, replaced) |
| Vision | Gemini Flash over REST (`httpx`) | OpenAI vision, Cloud Vision OCR, Tesseract |
| Validation | Pydantic v2 | manual dict checks |
| Settings | pydantic-settings, validated at startup | os.getenv |
| UI | Server-rendered Jinja2 | React SPA |
| Auth | PBKDF2 + HMAC-signed tokens (stdlib) | OAuth/SSO, JWT library |
| Email | Resend REST API, optional; log-only without a key | SMTP, SendGrid |
| Quality | pytest, ruff (lint + format), mypy, pre-commit, GitHub Actions (Phase 1) | flake8 + black + isort |
| Runtime | Render free web service; Docker image (slim, non-root, healthcheck); Compose with Postgres for local work | Railway, Fly.io |

## Key design decisions
Full table with reasons: `BUILD_LOG.md`, section 3. The load-bearing ones:
1. Model extracts, code decides (constitution 2).
2. Findings guide, humans decide; overriding needs a comment (FR-024).
3. Invariants in the database too: partial unique index for one ready version (FR-026), trigger for append-only history (FR-031).
4. All five steps created at upload; timings from `activated_at`/`decided_at` (FR-032).
5. Check runs in a background task after the response (FR-010); cache by SHA-256 (FR-015).
6. Images stored in the database (survive free-host restarts).

## Extraction contract
`app/extraction/schema.py::Extraction` is the contract between the model and the rules. The prompt in `gemini.py` lists the same fields. Rules only read this object, so a different model or an OCR pipeline can replace Gemini without touching the rules.

## Error handling
- Model: retry 429/5xx/network twice (1 s, 2 s); no retry on 4xx; invalid JSON or wrong shape -> FAILED check with reason.
- Workflow: `WorkflowError(status, message)` -> HTTP status in the API, a red message on screens.
- Any unexpected error in a check -> FAILED check, review continues (FR-014).

## Security
See NFR-001. Production refuses a default or short SECRET_KEY and a missing Postgres URL. Failed logins are throttled per email and address (in memory, one server). Every response carries X-Request-ID and security headers (CSP, nosniff, frame denial, HSTS on HTTPS). Server-side permission checks (FR-021, FR-022); file sniffing (FR-003); key in header, not URL; parameterised queries via ORM.

## Testing strategy
- Unit: rules on recorded readings (`tests/fixtures/extractions.json`) against the answer key; extractor against a mock HTTP transport.
- Integration: full workflow through the API with a fake extractor, on SQLite and Postgres.
- Contract: committed OpenAPI must match the app (Phase 6).
- Real-model accuracy: `python -m app.export_results` (needs a key), compared with the answer key.
