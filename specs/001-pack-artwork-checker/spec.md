# Spec 001: Pack artwork checker and version tracker

Status: Implemented (v1.1) · Owner: Ajay Mahto · Source: Pilgrim build challenge, track 03 brief

## 1. Problem
Pack artwork is reviewed by design, brand, regulatory, quality and the print vendor over WhatsApp and email. Files get lost, nobody knows which version is final, rounds take days because people don't know it's their turn, and a missing mandatory detail can stop a printed batch.

## 2. Users
| User | Needs |
|---|---|
| Designer | Upload a version, see what's wrong and where, fix and re-upload |
| Design lead, Brand manager, Regulatory, Quality, Print vendor | Know when it's their turn, see findings at a glance, approve or reject with a reason |
| Auditor / manager | Trust who approved what, when, and that nobody changed it later |

## 3. User stories
- **US-1** As a designer, I upload an artwork and within a minute see every problem with its rule and panel, so I can fix it before review.
- **US-2** As a reviewer, I see what is waiting on me and decide in one place, so rounds take minutes, not days.
- **US-3** As a reviewer, I reject with a comment, so design knows exactly what to change.
- **US-4** As a designer, I upload a corrected version and approvals restart, so nothing approved on an old file carries over.
- **US-5** As anyone, I see the full version history: final version, who approved or rejected each version and why, who it waits on, how long each step took.
- **US-6** As an auditor, I can verify that no approval was changed after the fact.
- **US-7** As a brand team, I download a CSV report of problems per artwork.

## 4. Functional requirements

### Upload and versions
- **FR-001** A designer or design lead can upload a PNG, JPEG or WebP image (max 10 MB) under an artwork code. Each upload creates a new numbered version; nothing is overwritten.
  - Given artwork A02 has v1, when a designer uploads a file under A02, then v2 is created and v1 is kept.
- **FR-002** Uploading a file identical (same SHA-256) to an earlier version of the same artwork is refused (409).
- **FR-003** Files are validated by content (magic bytes), not by name or declared type. Empty, oversized or non-image files are refused.

### Automated check
- **FR-010** After upload the system reads the artwork with a vision model into a fixed schema, then applies deterministic rules. The upload request returns before the check finishes.
- **FR-011** Every finding has a rule ID, an error type (UPPER_SNAKE_CASE), a panel where known, a human-readable detail and a severity (ERROR = rule broken, WARNING = needs a human look).
- **FR-012** The product is matched to the product master by closest name; a misspelled name still matches and is reported. An unmatched name produces PRODUCT_NOT_IN_MASTER and product-independent rules still run.
- **FR-013** Rules implemented (from `data/rules.md`): 1.1 product name, 1.2 net quantity (number + unit, unit fits product type, equals master, panels agree), 1.3 MRP (format, value), 1.4 tax-inclusive text, 1.5 batch number, 1.6 manufacturing date, 1.7 expiry (label, format, after manufacture), 1.8 manufacturer name and address with PIN, 1.9 licence number, 1.10 customer care, 1.11 ingredients (missing, extra, misspelled, order), 1.12 directions and cautions, 2.1 MRP and net quantity at least as large as ingredient text, 2.2 spelling of product name, ingredients and headings, 3.1 only approved claims (reworded claims judged by AI become warnings), 3.2 medical words, 3.3 absolute words.
- **FR-014** If the model call fails with a retryable error (429, 5xx, timeout, network), it is retried up to 4 times with exponential backoff (2, 4, 8 s) or the server's Retry-After. If the main model stays busy, the fallback models are tried in order. A 400/403 is not retried. If nothing works, the check is marked FAILED with the reason, and the version still enters review.
- **FR-015** Readings are cached by file SHA-256 and model, so the same file is never read twice.
- **FR-016** On the 12 sample artworks the rule engine reproduces the hand-made answer key (`tests/expected_check_results.csv`) with no misses and no false alarms, given correct readings.

### Approval workflow
- **FR-020** Every version has five approval steps in this order: design lead, brand manager, regulatory, quality, print vendor. Step 1 becomes active when the check finishes.
- **FR-021** Only a user with the active step's role can approve or reject. Out-of-turn attempts are refused (403).
- **FR-022** The user who uploaded a version can never approve or reject it, whatever their role.
- **FR-023** Rejecting requires a non-empty comment, cancels the remaining steps and sets the version to CHANGES_REQUESTED.
- **FR-024** Approving requires a comment when the latest check has ERROR findings or did not finish.
- **FR-025** A new upload supersedes every version of that artwork that is CHECKING, IN_REVIEW or CHANGES_REQUESTED, and starts again from step 1.
- **FR-026** After the fifth approval the version is READY_TO_PRINT. At most one version per artwork is READY_TO_PRINT; a previously ready version stays ready until a newer one becomes ready, then becomes SUPERSEDED. Enforced by the database.
- **FR-027** Concurrent decisions on the same version are serialised (row lock).

### History, timings and reports
- **FR-030** Every state change writes an audit event in the same transaction: ARTWORK_CREATED, VERSION_UPLOADED, VERSION_SUPERSEDED, CHECK_COMPLETED, CHECK_FAILED, STEP_ACTIVATED, STEP_APPROVED, STEP_REJECTED, READY_TO_PRINT.
- **FR-031** Audit events are append-only (Postgres trigger) and hash-chained; a verification endpoint reports whether the chain is intact and where it breaks.
- **FR-032** For each step the system shows who decided, when, the comment, how long it took (or how long it has been waiting); for each version the time from upload to ready.
- **FR-033** Each user sees the steps waiting on them, oldest first, excluding versions they uploaded.
- **FR-034** A CSV report (`artwork,error_type,detail`) can be downloaded per version and for the latest version of all artworks. Only ERROR findings are listed; a clean artwork has one `NONE` row; the detail starts with `[Rule x.y]`.
- **FR-035** `python -m app.export_results` writes `output/check_results.csv` for A01-A12 from the image files and compares it with the answer key.

### Access and notifications
- **FR-040** Users log in with email and password. Roles: designer, design_lead, brand_manager, regulatory, quality, print_vendor, admin. Admin can view everything and re-run checks but cannot approve.
- **FR-041** Demo users (one per role) are created on first start when `SEED_USER_PASSWORD` is set.
- **FR-042** When a step becomes active, users with that role are notified by email if email is configured; otherwise the event is logged. Notification failures never block the workflow. Each notification (sent or failed) is recorded in the history.

## 5. Non-functional requirements
- **NFR-001 Security:** secrets only in environment variables; salted PBKDF2 passwords; signed, expiring tokens; HttpOnly SameSite cookies; repeated failed logins are throttled; security headers on every response; production refuses unsafe settings.
- **NFR-002 Speed:** a check result is visible within a minute of upload (target under 30 seconds).
- **NFR-003 Cost:** a check costs under ₹1 of model usage; free tiers for hosting and database.
- **NFR-004 Quality:** automated tests for every FR; CI runs lint, type checks and tests on SQLite and Postgres for every push.
- **NFR-005 Operability:** schema changes through versioned migrations; structured logs with a request ID; health and readiness endpoints.
- **NFR-006 Portability:** runs locally with SQLite, with Docker Compose and Postgres, or on Render + Supabase.
- **NFR-007 Usability:** a reviewer can use it without training: clear status labels, whose turn it is, and only the actions they are allowed to take.

## 6. Out of scope (v1)
Editing artwork in the app, multi-page PDFs, user administration screens, password reset, SSO, mobile app.

## 7. Assumptions
See the Assumptions section of `BUILD_LOG.md`.
