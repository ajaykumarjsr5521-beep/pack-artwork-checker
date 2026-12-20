# Data model

```
products 1──* artworks 1──* artwork_versions 1──* check_runs 1──* findings
                                   │
                                   └──* approval_steps (5 per version)
users: uploaded_by, decided_by, actor_id
audit_events: append-only, hash-chained; refers to artwork, version, actor
```

| Table | Key columns | Notes |
|---|---|---|
| users | email (unique), role, password_hash | PBKDF2 `salt$hash` |
| products | code (unique), name, net_quantity, mrp_inr, ingredients (JSON list), approved_claims (JSON list) | Loaded from `product_master.csv` |
| artworks | code (unique), title, product_id (nullable) | product set by the first successful check |
| artwork_versions | artwork_id + version_no (unique), sha256, content (bytes, deferred), mime_type, uploaded_by, status | partial unique index: one READY_TO_PRINT per artwork |
| check_runs | version_id, status RUNNING/DONE/FAILED, model_name, extraction (JSON), error | many per version; latest wins |
| findings | check_run_id, rule_id, error_type, severity, panel, detail | |
| approval_steps | version_id + step_no (unique), role, status, activated_at, decided_at, decided_by, comment | |
| audit_events | action, payload (JSON), created_at, prev_hash, hash (unique) | trigger blocks UPDATE/DELETE in Postgres |

## Version states
```
CHECKING ──check done/failed──> IN_REVIEW ──5th approval──> READY_TO_PRINT ──newer version ready──> SUPERSEDED
                                   │  └──reject──> CHANGES_REQUESTED ──new upload──> SUPERSEDED
                                   └──new upload──> SUPERSEDED
```

## Step states
`WAITING -> ACTIVE -> APPROVED | REJECTED`; `WAITING/ACTIVE -> CANCELLED` when the version is rejected earlier or superseded.

## Invariants
1. At most one READY_TO_PRINT version per artwork (database index).
2. At most one ACTIVE step per version (workflow code).
3. A version is READY_TO_PRINT only if its five steps are APPROVED (workflow code, tested).
4. `decided_by != uploaded_by` for every decided step (workflow code, tested).
5. `audit_events[n].prev_hash == audit_events[n-1].hash` (verified by `/api/audit/verify`).
