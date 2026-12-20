# Traceability: requirements to tests

| Requirement | Tests |
|---|---|
| FR-001 versions, never overwrite | `test_workflow.py::test_full_review_of_a02` |
| FR-002 identical file refused | `test_workflow.py::test_full_review_of_a02` |
| FR-003 file validated by content | `test_workflow.py::test_non_image_is_refused` |
| FR-010 read then rules, async | `test_workflow.py::test_full_review_of_a02`, `test_extraction.py::test_reads_valid_answer_and_sends_key_in_header` |
| FR-011 finding fields | `test_rules.py::test_every_issue_names_a_rule` |
| FR-012 product matching | `test_rules.py::test_misspelled_name_still_finds_the_product`, `test_unknown_product_is_reported_and_generic_rules_still_run` |
| FR-013 rules | `test_rules.py::test_matches_answer_key[*]`, `test_rupee_symbol_is_accepted`, `test_quantities_and_dates`, `test_expiry_before_manufacture_is_caught`, `test_front_and_back_quantity_must_agree_without_master`, `test_ten_percent_is_not_a_hundred_percent_claim`, `test_reworded_claim_is_a_warning_when_ai_agrees`, `test_banned_claim_is_never_sent_to_ai` |
| FR-014 retries and failure | `test_extraction.py::test_retries_on_503_then_succeeds`, `test_does_not_retry_on_400`, `test_invalid_json_is_a_clear_error`, `test_wrong_shape_is_a_clear_error`, `test_waits_as_long_as_retry_after_says`, `test_falls_back_to_next_model_when_main_model_stays_busy`, `test_no_fallback_for_a_bad_request`, `test_overloaded_everywhere_is_a_clear_error`, `test_workflow.py::test_unseen_artwork_does_not_crash` |
| FR-015 cache | `test_workflow.py::test_check_reuses_earlier_reading_of_same_file` |
| FR-016 answer key | `test_rules.py::test_matches_answer_key[*]` (13 cases) |
| FR-020 five steps in order | `test_workflow.py::test_full_review_of_a02` |
| FR-021 only active role | `test_workflow.py::test_full_review_of_a02` |
| FR-022 uploader cannot decide | `test_workflow.py::test_design_lead_cannot_approve_own_upload`, `test_full_review_of_a02` |
| FR-023 reject needs comment | `test_workflow.py::test_full_review_of_a02` |
| FR-024 approve over errors needs comment | `test_workflow.py::test_full_review_of_a02`, `test_unseen_artwork_does_not_crash` |
| FR-025 new version restarts | `test_workflow.py::test_full_review_of_a02` |
| FR-026 one ready version | `test_setup.py::test_database_allows_only_one_ready_version_per_artwork`, `test_workflow.py::test_new_ready_version_replaces_old_ready_version` |
| FR-030/031 audit chain | `test_workflow.py::test_tampering_with_history_is_detected`, `test_full_review_of_a02` |
| FR-032 timings | `test_workflow.py::test_full_review_of_a02` |
| FR-033 queue | `test_workflow.py::test_screens_load` |
| FR-034 CSV | `test_workflow.py::test_export_matches_brief_format`, `test_unseen_artwork_does_not_crash` |
| FR-040/041 login, roles | `conftest.py::login`, `test_setup.py::test_api_needs_login`, `test_workflow.py::test_reviewers_cannot_upload` |
| NFR-001 key not in URL | `test_extraction.py::test_reads_valid_answer_and_sends_key_in_header` |
| NFR-005 migrations match models | `test_migrations.py::test_migrations_create_every_table`, `test_models_and_migrations_agree` |
| NFR-001 production settings validated | `test_hardening.py::test_production_refuses_default_secret_and_missing_database`, `test_production_accepts_safe_settings` |
| NFR-001 security headers | `test_hardening.py::test_every_response_has_request_id_and_security_headers`, `test_docs_page_still_loads_without_csp` |
| NFR-001 login throttling | `test_hardening.py::test_repeated_failed_logins_are_throttled`, `test_successful_login_clears_failures` |
| NFR-005 request IDs, readiness | `test_hardening.py::test_every_response_has_request_id_and_security_headers`, `test_unsafe_request_id_is_replaced`, `test_ready_reports_schema_revision` |
| FR-042 notifications | `test_notify.py` (6 tests: email on check, next role after approval, uploader excluded, log-only mode, failure never blocks, screen approval notifies once) |
| API contract | `test_contract.py::test_api_matches_committed_contract` |
