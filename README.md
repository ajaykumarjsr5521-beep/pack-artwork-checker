# Pack Artwork Checker

[![CI](https://github.com/ajaykumarjsr5521-beep/pack-artwork-checker/actions/workflows/ci.yml/badge.svg)](https://github.com/ajaykumarjsr5521-beep/pack-artwork-checker/actions/workflows/ci.yml)

Checks pack artwork against labelling rules and the product master in seconds, then takes each version through a five-step human approval chain with a history nobody can quietly change.

**Live:** https://pack-artwork-checker.onrender.com (free tier, so the first visit after a quiet spell takes about a minute to wake up).

Built for Pilgrim's build challenge, track 03. `BUILD_LOG.md` explains how it works and why; `specs/` holds the requirements it was built from.

## What it does
- **Upload** an artwork image (front and back panels). Each upload is a new version; nothing is overwritten.
- **Automated check**: Gemini reads the text into structured fields; plain Python rules compare it with `data/rules.md` and `data/product_master.csv`. Every finding names its rule and panel.
- **Approvals** in order: design lead, brand manager, regulatory, quality, print vendor. Only the role whose turn it is can act; the uploader can never approve; rejecting needs a comment; a new version restarts at step 1; only one version per artwork can be ready to print.
- **"Your turn" emails** to the next reviewer (optional, via Resend).
- **History**: every event is stored once in a hash chain. `/audit` shows whether the chain is intact.
- **Reports**: CSV per version, or for all artworks (`artwork,error_type,detail`).

## Quick start

### With Docker (app + Postgres)
```bash
cp .env.example .env        # add GEMINI_API_KEY to turn on automated reading
docker compose up --build
```
Open http://127.0.0.1:8000 and log in as a demo user below (password `demo-password` unless you set `SEED_USER_PASSWORD`).

### With Python (SQLite)
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # set SEED_USER_PASSWORD, and GEMINI_API_KEY for automated reading
uvicorn app.main:app --reload
```
The API is documented at http://127.0.0.1:8000/docs.

| Role | Email |
|---|---|
| Designer | designer@example.com |
| Design lead | design.lead@example.com |
| Brand manager | brand@example.com |
| Regulatory | regulatory@example.com |
| Quality | quality@example.com |
| Print vendor | print.vendor@example.com |
| Admin (sees everything, can re-run checks, cannot approve) | admin@example.com |

## Configuration
All settings are environment variables (see `.env.example`), validated at startup by `app/config.py`. In production (`APP_ENV=production`) the app refuses to start without a strong `SECRET_KEY` and a Postgres `DATABASE_URL`.

| Name | What it is |
|---|---|
| `DATABASE_URL` | Postgres URL (Supabase "Session pooler" URI). Empty = local SQLite file |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_THINKING_LEVEL` | Vision model for reading labels. Without a key, checks fail with a clear message and reviewers check by eye |
| `SECRET_KEY` | Signs login tokens |
| `SEED_USER_PASSWORD` | Password for demo users, created only when there are no users |
| `RESEND_API_KEY`, `NOTIFY_FROM`, `APP_BASE_URL` | Optional "your turn" emails |
| `LOGIN_MAX_FAILURES`, `LOGIN_WINDOW_SECONDS` | Login throttling |

## Check results for A01-A12
```bash
python -m app.export_results
```
Reads each image with Gemini, applies the rules, writes `output/check_results.csv` (and what the model read, in `output/extractions/`), and compares the result with the hand-made answer key in `tests/expected_check_results.csv`.

## Development
Spec-driven: every change starts in `specs/` (requirement and acceptance criteria), then a failing test, then code. See [specs/README.md](specs/README.md).

```bash
pre-commit install                         # format, lint and type-check on every commit
pytest --cov                               # tests (recorded model readings, no API calls)
TEST_DATABASE_URL=postgresql://... pytest  # the same tests on Postgres
ruff format . && ruff check . && mypy app  # what CI runs
alembic revision --autogenerate -m "..."   # after changing app/models.py
python -m app.openapi_export               # after changing the API
```
CI (GitHub Actions) runs lint, type checks, tests on SQLite and on Postgres, and a Docker build on every push. Commits follow Conventional Commits.

## Deploy (Render + Supabase, free tiers)
1. Supabase: new project, then **Connect** > **Session pooler** and copy the URI. Put the database password in place of the password placeholder.
2. Render: either **New > Blueprint** with this repo (`render.yaml`), or **New > Web Service** from this repo, which builds the `Dockerfile` and needs no start command. Set these environment variables:

| Name | Value |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL` | the Supabase session pooler URI |
| `GEMINI_API_KEY` | your Gemini key |
| `SEED_USER_PASSWORD` | password for the demo users |
| `SECRET_KEY` | random text of 32+ characters |
| `PYTHON_VERSION` | `3.12.8` (only for the non-Docker runtime) |

3. Open the URL. Migrations, products and demo users are set up on first start. `/health` is the liveness check, `/ready` checks the database and schema version.

If `DATABASE_URL` is missing outside production, the app falls back to a local SQLite file; with `APP_ENV=production` it refuses to start instead, so a missing setting is caught at once.

The free Render service sleeps when idle; the first request after a break takes about a minute.

## Demo helper
`python scripts/approve_chain.py` signs in as each reviewer in turn and approves the latest version of an artwork (A02 by default) on the live app, so the full chain can be shown in a minute. It asks for the demo users' password without showing it, or reads `SEED_USER_PASSWORD` from the environment. Use `--base-url http://127.0.0.1:8000` for a local run and `--code` for another artwork.

## Layout
| Path | What |
|---|---|
| `app/main.py` | App, health and readiness |
| `app/api.py`, `app/web.py`, `app/templates/` | JSON API and screens (thin layers) |
| `app/workflow.py` | Upload, approve, reject, every permission check |
| `app/checking.py` | Runs extraction + rules after an upload |
| `app/extraction/` | Gemini client and the fields it must return |
| `app/rules.py` | One function per rule |
| `app/audit.py` | Hash-chained history and its verification |
| `app/notify.py` | "Your turn" notifications |
| `app/config.py`, `app/observability.py`, `app/throttle.py`, `app/security.py` | Settings, logs and headers, login throttling, passwords and tokens |
| `app/models.py`, `migrations/` | Tables and Alembic migrations |
| `specs/` | Constitution, spec, plan, data model, tasks, API contract, traceability |
| `tests/` | Answer key, recorded readings and tests |
