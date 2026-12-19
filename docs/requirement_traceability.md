# Requirement traceability and results

Requirement IDs and acceptance criteria (AC) are defined in [specification.md](specification.md). Edge cases, with results per category, are in [edge_cases.md](edge_cases.md). Code is in `src/bonterra/`.

| Requirement | Implementation | Tests |
|---|---|---|
| REQ-001 submit | `service.py` `create_assistance_request`; `schema.sql` `no_edits` | `test_ac1_new_request_is_pending_and_reserves_nothing`, `test_unknown_participant_or_fund_is_refused`, `test_ac22_a_submitted_request_cannot_be_edited` |
| REQ-002 approve | `approve_assistance_request`, `_move`; `schema.sql` `check_transition` | `test_ac2_ac3_approval_reserves_and_payment_does_not_reduce_available_again` |
| REQ-003 reject | `reject_assistance_request`, `_move` | `test_ac4_rejection_leaves_funding_unchanged` |
| REQ-004 pay | `record_payment`, `_move` | `test_ac2_ac3_approval_reserves_and_payment_does_not_reduce_available_again`, `test_decision_and_payment_record_who_did_them` |
| REQ-005 retrieve requests | `get_assistance_request`, `list_assistance_requests` | `test_ac10_every_role_can_read`, `test_every_tool_works_through_mcp` |
| REQ-006 funding summaries | `get_funding_summary`; `schema.sql` `fund_summary` | `test_ac16_nonprofit_summary_is_the_sum_of_its_funds` |
| REQ-007 look up participants, funds | `list_participants`, `list_funds` | `test_ac10_every_role_can_read` |
| FIN-001 no overspending | `schema.sql` `check_transition` | `test_ac6_ac7_fund_can_be_emptied_but_not_overspent`, `test_paid_money_still_counts_against_the_fund`, `test_pending_requests_may_exceed_the_fund_but_approvals_may_not`, `test_ac8_competing_approvals_cannot_overspend`, `test_ac8_competing_server_processes_cannot_overspend` |
| FIN-002 no duplicate effects | `schema.sql` `check_transition` | `test_ac4_ac5_only_the_allowed_transitions_work`, `test_ac9_competing_payments_pay_once`, `test_ac19_approving_and_rejecting_one_request_together_has_one_winner`, `test_ac21_retry_after_a_lost_response_has_no_second_effect` |
| FIN-003 exact cents | `service.py` `Cents`; `STRICT` and `CHECK` in `schema.sql` | `test_ac13_invalid_input_is_refused_and_named`, `test_database_itself_refuses_amounts_that_are_not_positive_whole_cents`, `test_huge_amounts_stay_exact_to_the_cent` |
| FIN-004 failures change nothing | One `UPDATE` per action in `_move` | `refused()` in `conftest.py` compares all request rows around every refusal; `test_ac20_a_fault_halfway_rolls_everything_back` |
| SEC-001 nonprofit isolation | `nonprofit_id` filter in every query; foreign keys in `schema.sql` | `test_ac11_another_nonprofits_records_look_missing`, `test_ac11_lists_and_totals_show_only_your_own_nonprofit` |
| SEC-002 roles | `service.py` `authorize` | `test_ac10_each_write_is_refused_for_every_other_role`, `test_ac10_every_role_can_read` |
| SEC-003 trusted identity | `authorize`; `server.py` `main` | `test_ac12_missing_or_unknown_identity_is_refused`, `test_ac12_ac17_server_refuses_to_start` |
| SEC-004 claims grant nothing | No tool takes a role, staff or nonprofit argument | `test_ac14_claims_in_arguments_or_stored_text_grant_nothing`, `test_tools_are_discoverable_and_fully_described` |
| SEC-005 no internal errors shown | `server.py` `Server.call_tool` | `test_ac15_unexpected_faults_are_logged_but_not_shown`, `test_ac13_missing_argument_bad_status_and_unknown_tool` |
| NFR-001 persistence, safe startup | `database.py` `connect` (never creates a file), `reset` | `test_ac17_ac18_the_300_dollar_story_across_three_server_processes`, `test_ac12_ac17_server_refuses_to_start` |
| NFR-002 stdio, logs apart | `server.py` `main` | `test_ac15_logs_go_to_stderr_and_stdout_carries_only_the_protocol`, `test_ac17_ac18_the_300_dollar_story_across_three_server_processes` |
| NFR-003 pinned, one command each | `pyproject.toml`, `requirements.txt`, `scripts/` | README followed in a clean copy (below) |

## Results, 2026-12-20

Windows 11, `mcp` 1.30.0.

| Check | Result |
|---|---|
| Full test suite, Python 3.12.10 and 3.13.14 | 104 passed, 0 failed, 0 skipped, on both |
| Ruff lint and format | Clean |
| README followed in a clean copy, Python 3.12 and 3.13 | Setup, reset, demo and tests worked |
| Rules broken on purpose, one at a time, in copies | 35 breaks; 34 caught at once, 1 only after a test was improved |

**Failures along the way:** the edge-case review exposed two real defects, both fixed and tested. An unexpected constraint failure during approval showed the client raw database text, although nothing was saved wrongly (AC20). And on Windows, reset failed while any server had the database open. One new test created its own data inside a "nothing may change" check and failed; the test was wrong, not the service. One deliberate break was missed at first; see example 3 in [ai_workflow.md](ai_workflow.md).

**Not run:** a real AI client such as Claude Desktop, macOS or Linux, load tests.

## Competing approvals

How it works is in section 6 of the specification: the check and the reservation are one SQL statement, and SQLite lets one writer in at a time. SQLite's own query plan confirms that the write lock is taken before the statement reads anything.

How it was verified:
- Ten threads, each with its own connection, approve $200 requests on a $500 fund at the same instant, ten times over. Exactly 2 succeed every time.
- Four separate server processes do the same through MCP. Exactly 2 succeed.
- To prove these tests can fail, the check was moved into Python, just before the `UPDATE`. The fund was overspent: the thread race caught it, and the process race caught it in 6 of 6 tries.
