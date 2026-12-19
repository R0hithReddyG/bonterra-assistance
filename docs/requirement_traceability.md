# Requirement traceability and results

Requirements and acceptance criteria (AC) are defined in [specification.md](specification.md). Code is in `src/bonterra/`. Every automated test appears below at least once, edge cases included.

| Requirement | Implementation | Tests |
|---|---|---|
| REQ-001 submit | `service.py` `create_assistance_request`; `schema.sql` `no_edits` | `test_ac1_new_request_is_pending_and_reserves_nothing`, `test_unknown_participant_or_fund_is_refused`, `test_simultaneous_submissions_are_all_stored`, `test_ac22_a_submitted_request_cannot_be_edited` |
| REQ-002 approve, REQ-004 pay | `approve_assistance_request`, `record_payment`, `_move`; `schema.sql` `check_transition` | `test_ac2_ac3_approval_reserves_and_payment_does_not_reduce_available_again`, `test_decision_and_payment_record_who_did_them` |
| REQ-003 reject, with a reason | `reject_assistance_request`, `_move`; `CHECK` on `reject_reason` in `schema.sql` | `test_ac4_rejection_leaves_funding_unchanged`, `test_ac23_every_role_can_read_why_a_request_was_rejected`, `test_ac23_the_database_ties_a_reason_to_every_rejection_and_nothing_else`, `test_ac23_a_rejection_without_a_proper_reason_is_refused` |
| REQ-005 requests, REQ-007 lookups | the `get_` and `list_` methods | `test_ac10_every_role_can_read`, `test_every_tool_works_through_mcp` |
| REQ-006 summaries | `get_funding_summary`; `schema.sql` `fund_summary` | `test_ac16_nonprofit_summary_is_the_sum_of_its_funds` |
| FIN-001 no overspending | `schema.sql` `check_transition` | `test_ac6_ac7_fund_can_be_emptied_but_not_overspent`, `test_paid_money_still_counts_against_the_fund`, `test_pending_requests_may_exceed_the_fund_but_approvals_may_not`, `test_a_fund_with_no_allocation_approves_nothing`, `test_ac8_competing_approvals_cannot_overspend`, `test_ac8_two_300_dollar_requests_compete_for_500_dollars`, `test_ac8_competing_server_processes_cannot_overspend`, `test_simultaneous_approvals_all_succeed_when_there_is_enough_money` |
| FIN-002 no duplicate effects | `schema.sql` `check_transition` | `test_ac4_ac5_only_the_allowed_transitions_work`, `test_ac9_competing_approvals_of_one_request_reserve_once`, `test_ac9_competing_payments_pay_once`, `test_ac19_approving_and_rejecting_one_request_together_has_one_winner`, `test_ac21_retry_after_a_lost_response_has_no_second_effect` |
| FIN-003 exact cents | `service.py` `Cents`; `STRICT` and `CHECK` in `schema.sql` | `test_ac13_invalid_input_is_refused_and_named`, `test_database_itself_refuses_amounts_that_are_not_positive_whole_cents`, `test_one_cent_is_the_smallest_request`, `test_uneven_amounts_add_up_to_exactly_the_allocation`, `test_huge_amounts_stay_exact_to_the_cent` |
| FIN-004 failures change nothing | One `UPDATE` per action in `_move` | `refused()` in `conftest.py` compares all requests around every refusal; `test_ac20_a_fault_halfway_rolls_everything_back`, `test_ac20_a_locked_database_changes_nothing_and_can_be_retried`, `test_ac20_a_process_that_dies_before_committing_leaves_no_trace` |
| SEC-001 nonprofit isolation | `nonprofit_id` filter in every query; foreign keys in `schema.sql` | `test_ac11_another_nonprofits_records_look_missing`, `test_ac11_lists_and_totals_show_only_your_own_nonprofit`, `test_ac11_guessing_an_id_does_not_reveal_whether_it_exists` |
| SEC-002 roles | `service.py` `authorize` | `test_ac10_each_write_is_refused_for_every_other_role`, `test_ac10_every_role_can_read` |
| SEC-003 trusted identity | `authorize`; `server.py` `main` | `test_ac12_missing_or_unknown_identity_is_refused`, `test_ac12_ac17_server_refuses_to_start`, `test_ac12_client_gets_an_error_not_a_hang_when_the_server_will_not_start`, `test_a_staff_identity_cannot_exist_twice` |
| SEC-004 claims grant nothing | No tool takes a role, staff or nonprofit argument | `test_ac14_claims_in_arguments_or_stored_text_grant_nothing`, `test_sql_in_arguments_is_only_text`, `test_tools_are_discoverable_and_fully_described` |
| SEC-005 no internal errors shown | `server.py` `Server.call_tool` | `test_ac15_unexpected_faults_are_logged_but_not_shown`, `test_ac13_missing_argument_bad_status_and_unknown_tool` |
| NFR-001 persistence, safe startup | `database.py` `connect` (never creates a file), `reset` | `test_ac17_ac18_the_300_dollar_story_across_three_server_processes`, `test_ac17_text_survives_stdio_and_a_server_restart`, `test_reset_restores_the_sample_data_even_while_servers_are_connected`, `test_reset_repairs_a_damaged_database_file` |
| NFR-002 stdio, logs apart | `server.py` `main` | `test_ac15_logs_go_to_stderr_and_stdout_carries_only_the_protocol` |
| NFR-003 pinned, one command each | `pyproject.toml`, `requirements.txt`, `scripts/` | README followed in a fresh clone |

## Results, 2026-12-20

Windows 11, Python 3.12.10 and 3.13.14, `mcp` 1.30.0. Nothing failed or was skipped, and Ruff is clean.

| Test file | Passed |
|---|---|
| `test_funding.py` | 13 |
| `test_requests.py` | 19 |
| `test_concurrency.py` | 7 |
| `test_authorization.py` | 11 |
| `test_database.py` | 16 |
| `test_mcp.py` | 38 |
| `test_mcp_e2e.py` (real stdio) | 9 |
| **Total** | **113** |

**Defects found and fixed along the way:** an unexpected constraint failure showed the client raw database text, and on Windows a reset failed while any server had the database open.

**Not run:** a real AI client such as Claude Desktop, macOS or Linux, load, a full disk or power loss.

## Competing approvals

The check and the reservation are one SQL statement, and SQLite lets one writer in at a time ([section 6](specification.md#6-retries-and-competing-calls)). Verified three ways:

- Ten threads with their own connections approve $200 requests on a $500 fund at the same instant, ten times over. Exactly 2 succeed every time.
- Four separate server processes do the same through MCP. Exactly 2 succeed.
- With the check moved into Python, just before the `UPDATE`, the fund was overspent and both tests failed. In all, the code was broken on purpose 35 times this way. The tests caught 34 at once, and the last after one test was improved.
