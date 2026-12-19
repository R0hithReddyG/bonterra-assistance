# Edge cases

Every row names an automated test. Requirement IDs are in [specification.md](specification.md).

## Results, 2026-12-20

| Category | Requirements | Run | Passed | Failed | Skipped |
|---|---|---|---|---|---|
| Money (`test_funding.py`) | FIN-001, FIN-003, REQ-002, REQ-004, REQ-006 | 13 | 13 | 0 | 0 |
| Lifecycle (`test_requests.py`) | REQ-001 to REQ-004, FIN-002 | 16 | 16 | 0 | 0 |
| Competing calls (`test_concurrency.py`) | FIN-001, FIN-002 | 7 | 7 | 0 | 0 |
| Permissions and isolation (`test_authorization.py`) | SEC-001 to SEC-003, REQ-005, REQ-007 | 11 | 11 | 0 | 0 |
| Database failures (`test_database.py`) | FIN-002, FIN-004, NFR-001 | 16 | 16 | 0 | 0 |
| MCP and input (`test_mcp.py`) | SEC-003 to SEC-005, FIN-003 | 32 | 32 | 0 | 0 |
| MCP over real stdio (`test_mcp_e2e.py`) | NFR-001, NFR-002, FIN-001, FIN-002 | 9 | 9 | 0 | 0 |
| **Total** | | **104** | **104** | **0** | **0** |

## Money

| Edge case | Test |
|---|---|
| Zero, negative, or a fraction of a cent | `test_ac13_invalid_input_is_refused_and_named`, `test_database_itself_refuses_amounts_that_are_not_positive_whole_cents` |
| One cent, the smallest amount | `test_one_cent_is_the_smallest_request` |
| Exactly the available amount; one cent too much | `test_ac6_ac7_fund_can_be_emptied_but_not_overspent` |
| Fund already empty; fund with no allocation | `test_paid_money_still_counts_against_the_fund`, `test_a_fund_with_no_allocation_approves_nothing` |
| Pending requests add up to more than the fund | `test_pending_requests_may_exceed_the_fund_but_approvals_may_not` |
| Payment moves committed to paid; rejection changes nothing | `test_ac2_ac3_approval_reserves_and_payment_does_not_reduce_available_again`, `test_ac4_rejection_leaves_funding_unchanged` |
| Uneven amounts use up the whole allocation | `test_uneven_amounts_add_up_to_exactly_the_allocation` |
| Amount too large for a float to hold exactly | `test_huge_amounts_stay_exact_to_the_cent` |

## Lifecycle and retries

| Edge case | Test |
|---|---|
| All 12 combinations of status and action | `test_ac4_ac5_only_the_allowed_transitions_work` |
| Editing after submission | `test_ac22_a_submitted_request_cannot_be_edited` |
| Saved, but the response is lost, then retried | `test_ac21_retry_after_a_lost_response_has_no_second_effect` |

## Competing calls

| Edge case | Test |
|---|---|
| Two $300 requests for one $500 fund | `test_ac8_two_300_dollar_requests_compete_for_500_dollars` |
| Ten requests for one fund; four separate server processes | `test_ac8_competing_approvals_cannot_overspend`, `test_ac8_competing_server_processes_cannot_overspend` |
| One request approved, or paid, ten times at once | `test_ac9_competing_approvals_of_one_request_reserve_once`, `test_ac9_competing_payments_pay_once` |
| One request approved and rejected at once | `test_ac19_approving_and_rejecting_one_request_together_has_one_winner` |
| Enough money for all; ten submissions at once | `test_simultaneous_approvals_all_succeed_when_there_is_enough_money`, `test_simultaneous_submissions_are_all_stored` |

## Permissions and isolation

| Edge case | Test |
|---|---|
| Every write by every wrong role; every read by every role | `test_ac10_each_write_is_refused_for_every_other_role`, `test_ac10_every_role_can_read` |
| Missing or unknown identity; the same identity twice | `test_ac12_missing_or_unknown_identity_is_refused`, `test_a_staff_identity_cannot_exist_twice` |
| Another nonprofit's participant, fund or request | `test_ac11_another_nonprofits_records_look_missing`, `test_ac11_lists_and_totals_show_only_your_own_nonprofit` |
| Guessing a request ID | `test_ac11_guessing_an_id_does_not_reveal_whether_it_exists` |
| Forged role or nonprofit; instructions hidden in text | `test_ac14_claims_in_arguments_or_stored_text_grant_nothing` |
| SQL in an argument | `test_sql_in_arguments_is_only_text` |

## Database failures

| Edge case | Test |
|---|---|
| A fault after the row changed, during approval or payment | `test_ac20_a_fault_halfway_rolls_everything_back` |
| Database locked by another writer | `test_ac20_a_locked_database_changes_nothing_and_can_be_retried` |
| The process dies before committing | `test_ac20_a_process_that_dies_before_committing_leaves_no_trace` |
| Missing or damaged database file at startup | `test_ac12_ac17_server_refuses_to_start` |
| Restart keeps data; only reset clears it | `test_ac17_text_survives_stdio_and_a_server_restart`, `test_reset_restores_the_sample_data_even_while_servers_are_connected`, `test_reset_repairs_a_damaged_database_file` |

## MCP

| Edge case | Test |
|---|---|
| Tools, descriptions and schemas are listed without calling them | `test_tools_are_discoverable_and_fully_described` |
| Missing, null, wrong type, `NaN`, `Infinity`, unknown tool | `test_ac13_invalid_input_is_refused_and_named`, `test_ac13_missing_argument_bad_status_and_unknown_tool` |
| Blank or overlong purpose; Unicode; exactly 200 characters | `test_ac13_invalid_input_is_refused_and_named`, `test_ac17_text_survives_stdio_and_a_server_restart` |
| Server will not start: the client gets an error, not a hang | `test_ac12_client_gets_an_error_not_a_hang_when_the_server_will_not_start` |
| stdout stays clean, also with debug logging on | `test_ac15_logs_go_to_stderr_and_stdout_carries_only_the_protocol` |

## Choices worth knowing

- **Amounts are whole cents, never decimals.** $1.99 is `199`. `1.99`, `"300"` and `"300.00"` are all refused, so there is nothing to parse or round.
- **An unknown tool** comes back as a tool error (`INVALID_INPUT`), because that is how the MCP SDK reports it.
- **SQL in an ID** gets the same `NOT_FOUND` as any other unknown ID.

**Not tested:** a full disk or power loss, database damage while running, load, macOS or Linux, and a real AI client.
