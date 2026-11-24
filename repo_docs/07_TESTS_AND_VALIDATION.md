# Tests & Validation

## Test suite

`tests/test_professor_baseline.py` covers the slotted workload and frame model. `tests/test_simulator_entrypoints.py` exercises schedule and statistics output, checkpoint compatibility, and recovery from a failed write. The following groups come from `tests/test_scheduler.py`.

| Group | Tests | What They Verify |
|---|---|---|
| Algorithm against ground truth | `test_2approximation_against_bruteforce_with_invariants`, `test_exact_bruteforce_soundness`, `test_lower_bound_never_exceeds_opt`, `test_ilp_matches_bruteforce` | w* ≤ OPT and load ≤ 2·OPT on random instances, reduced costs ≥ 0, B&B and ILP match exhaustive search, lower bound ≤ OPT |
| Regressions | `test_deadline_violation_with_ids_above_list_length`, `test_single_machine_does_not_crash`, `test_binary_search_upper_bound_covers_opt`, `test_released_packet_runs_before_a_later_urgent_one`, `test_high_priority_packet_takes_slot_from_low_priority_blocker`, `test_carryover_allows_exactly_max_cycles`, `test_packet_with_no_usable_machine_is_dropped_not_a_bystander` | One test per fixed bug |
| Physical model | `test_scheduler_airtime_includes_mac_header_and_matches_energy_model`, `test_lorawan_energy_model_datasheet_values`, `test_duty_cycle_limit_masks_machines_and_changes_illegal_periods` | SF7 61.696 ms, SF12 1482.752 ms, same airtime in scheduler and energy model, duty-cycle mask |
| Validators | `test_validator_rejects_release_and_duplicate_errors`, `test_branch_and_bound_reports_time_limit`, `test_certificate_never_claims_feasibility` | Bad schedules are rejected, timeouts are reported, the bound never claims feasibility |
| End-to-end | `test_end_to_end_scheduler`, `test_end_to_end_energy_scheduler`, `test_cyclic_runs_in_both_deadline_modes`, and the cyclic tests | Full runs satisfy all schedule invariants, entries + drops = n |

### Running Tests

```bash
python -m pytest tests/ -v
```

---

## Invariant Checker (validator/invariant_checker.py)

### Invariants Checked (when `check_invariants` is on)

#### 1. Assignment Feasibility (`check_assignment_feasibility`)
Every job must be assigned to a machine with ToA ≤ w:
```
P[i][α(i)] ≤ w  for all i
```

#### 2. Reduced-Cost Optimality (`check_reduced_cost_optimality`)
All reduced costs in the residual graph must be ≥ 0, checked after each potential update:
- Backward: -C[i][j] - π_mach[j] + π_job[i] ≥ 0
- Forward: C[i][j] - π_job[i] + π_mach[j] ≥ 0

#### 3. Load Bound
Final load ≤ 2w*, raised as `InvariantError`. `check_load_bounds` reports M⁺/M⁰/M⁻ sizes for debugging.

#### 4. Schedule Validity (`check_schedule_validity`)
- **Non-preemption**: No overlaps on same machine
- **Release**: start_time ≥ release_time for all scheduled
- **Deadline compliance**: finish_time ≤ deadline for all scheduled
- **Single scheduling**: each packet appears once
- **Demod limit**: Max concurrent demodulations ≤ limit (event sweep)

### Error Handling

```python
class InvariantError(Exception):
    """Raised when an algorithm invariant is violated."""
```

---

## Bruteforce Verification (validator/bruteforce_comparator.py)

### Naive Brute Force (`naive_bruteforce_makespan`)
- **Zero heuristics, zero pruning** — evaluates every possible assignment
- Cartesian product: Π_{i=0}^{n-1} {j : P[i][j] < INF}
- Used as ground truth on small instances

### Branch-and-Bound (`exact_optimal_makespan`)
- LPT (Longest Processing Time first) greedy seed for tight upper bound
- Pruning: capacity check (loads[j] + P[i][j] ≥ best_cmax) and volume lower bound
- Column-signature symmetry breaking: skip isomorphic empty machines
- Time limit: configurable (default 120s). Returns `proven=False` if it stops early, so the value is then only the best found

### Soundness Verification (`verify_bruteforce_soundness`)
- 25 randomised trials (n=3–7, m=2–4) in standalone function (`test_exact_bruteforce_soundness` runs 15 in pytest)
- Confirms naive == B&B on every trial
- This is evidence that the B&B solver is exact, not a proof

### Benchmark Runner (`run_makespan_comparison_benchmark`)
- Tests n = 5, 8, 10, 12, 15, 18, 20 from the full packet set
- Compares 2-approx vs exact OPT on each size
- Reports whether each OPT was proven

### Scheduled Packet Comparison (`compare_scheduled_packets_opt`)
- Takes the scheduled packets from output/schedule.json
- Computes the lower bound and best makespan found on all machines
- Reports load against both. When packets were dropped, a ratio above 2 here does not break the guarantee, which refers to the Phase 1 packets

---

## Validation Flow in main.py

```
1. Run scheduler → ScheduleResult. With check_invariants, the scheduler also checks
   Phase 1 reduced costs, assignment feasibility, load ≤ 2w*, and the schedule.
2. If --ilp and not cyclic:
   → ilp_optimal_makespan on the last Phase 1 packets, all machines, 30 s limit
   → Reports makespan, whether it is proven, and the ratio
3. If config.validation.check_invariants and entries exist:
   → check_schedule_validity(entries, machines, H_ms, max_demod)
   → On failure: print the error, exit with code 1, write no output
```
