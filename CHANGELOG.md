# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions: [Semantic Versioning](https://semver.org/).

## [Unreleased]
### Fixed
- A brand name read in front of the product name ("PILGRIM Rosemary Hair Growth Oil") no longer counts as a spelling error; the reading prompt also asks for the name without the brand. Found on the first live upload, where the fallback model included the brand.

## [1.2.0] - 2026-12-20
### Added
- Fallback models (`GEMINI_FALLBACK_MODELS`) when the main Gemini model stays overloaded.
- `python -m app.export_results` re-uses readings saved by earlier runs; `--fresh` reads again.

### Changed
- Retries: up to 4 attempts with 2/4/8 s backoff, honouring Retry-After; 2-minute read timeout.

## [1.1.0] - 2026-12-20
### Added
- Specs: constitution, spec with numbered requirements and acceptance criteria, plan, data model, tasks, traceability, API contract with a drift test.
- Alembic migrations, run on start; test that models and migrations agree.
- Validated settings (pydantic-settings); production refuses unsafe settings.
- JSON logs with request IDs, `/ready` endpoint, security headers, login throttling.
- "Your turn" email notifications through Resend, recorded in the history.
- Dockerfile and Docker Compose with Postgres.
- CI: lint (ruff), type checks (mypy), tests on SQLite and Postgres, Docker build. Pre-commit hooks.

### Changed
- Schema is created by migrations instead of `create_all`.
- `/health` no longer touches the database (liveness only).

## [1.0.0] - 2026-12-19
### Added
- Hand-made answer key for A01-A12.
- FastAPI backend, Postgres/SQLite models, product seeding.
- Gemini extraction with retries, validation and caching.
- Rule engine (rules 1.1-1.12, 2.1, 2.2, 3.1-3.3) matching the answer key.
- Five-step approval workflow with server-side permissions, hash-chained history, screens, API and CSV reports.
