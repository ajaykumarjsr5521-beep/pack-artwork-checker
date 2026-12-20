# Tasks 001

Status: [x] done · [ ] to do. Each task names the requirements it serves.

## Phase A: Answer key (done Sat 19 Dec)
- [x] A1 Check all 13 artworks by hand against rules.md and the product master (FR-016)
- [x] A2 Write `tests/expected_check_results.csv` and `ANSWER_KEY.md` (FR-016, FR-034)

## Phase B: Backend skeleton and data (done Sat 19 Dec)
- [x] B1 Settings from environment, database connection (NFR-001)
- [x] B2 Tables, partial unique index, audit trigger (FR-026, FR-031)
- [x] B3 Seed products from CSV; health endpoint (FR-012)

## Phase C: Extraction (done Sat 19 Dec)
- [x] C1 Extraction schema (FR-010)
- [x] C2 Gemini client: JSON mode, retries, validation, key in header, token usage (FR-010, FR-014, NFR-003)
- [x] C3 Recorded readings for the 13 artworks (FR-016)

## Phase D: Rules and workflow (done Sat 19 Dec)
- [x] D1 Rule engine, one function per rule (FR-011, FR-012, FR-013)
- [x] D2 Upload, approve, reject with permission checks (FR-001..FR-003, FR-020..FR-027)
- [x] D3 Background check with cache and failure handling (FR-010, FR-014, FR-015)
- [x] D4 Hash-chained audit and verification (FR-030, FR-031)

## Phase E: Screens, API and reports (done Sat 19 Dec)
- [x] E1 JSON API and login (FR-040, FR-041)
- [x] E2 Screens: login, dashboard with queue, artwork page, history check (FR-032, FR-033, NFR-007)
- [x] E3 CSV report and export script (FR-034, FR-035)

## Phase 0: Specs (Sun 20 Dec)
- [x] 0.1 Constitution, spec with FR/NFR and acceptance criteria, plan, data model, tasks, traceability

## Phase 1: Quality tooling and CI (NFR-004)
- [x] 1.1 `pyproject.toml`: project metadata, pytest, ruff, mypy, coverage config
- [x] 1.2 Split runtime and dev requirements
- [x] 1.3 Fix lint, format and type findings
- [x] 1.4 pre-commit hooks
- [x] 1.5 GitHub Actions: lint, type check, tests on SQLite and on a Postgres service

## Phase 2: Migrations (NFR-005)
- [x] 2.1 Alembic set up; initial migration with partial index and audit trigger
- [x] 2.2 App start runs migrations instead of create_all
- [x] 2.3 Test: migrated schema matches the models

## Phase 3: Hardening (NFR-001, NFR-005)
- [ ] 3.1 pydantic-settings with validation; refuse default secret in production
- [ ] 3.2 Structured logs with request ID; readiness endpoint
- [ ] 3.3 Throttle repeated failed logins
- [ ] 3.4 Security headers

## Phase 4: Notifications (FR-042)
- [ ] 4.1 Email the active role when a step becomes active (Resend API, optional), never blocking
- [ ] 4.2 Tests with a mock HTTP transport

## Phase 5: Containers (NFR-006)
- [ ] 5.1 Dockerfile (slim, non-root, healthcheck)
- [ ] 5.2 docker-compose with Postgres for local development

## Phase 6: Docs and release
- [ ] 6.1 Generate `contracts/openapi.json`; test that it matches the app
- [ ] 6.2 CHANGELOG, README (CI badge, phases), BUILD_LOG updates
- [ ] 6.3 Tag v1.1.0

## Phase 7: Submission (owner: Ajay)
- [ ] 7.1 Add Gemini key; run `python -m app.export_results`; commit `output/check_results.csv`
- [ ] 7.2 Deploy (Supabase + Render); rehearse the A02 review on the live link
- [ ] 7.3 Fill BUILD_LOG TODOs; record the video; submit on the portal
