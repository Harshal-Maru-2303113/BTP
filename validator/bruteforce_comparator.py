"""Brute-Force Optimal vs. 2-Approximation Comparator.

Provides:
  1. Naive unpruned exhaustive Brute-Force solver (exact baseline)
  2. Exact Branch-and-Bound solver with column-signature symmetry breaking
  3. Randomized check of naive vs branch-and-bound
  4. Multi-instance empirical approximation ratio evaluation (N = 5 to 20)
  5. Comparison of the scheduled simulation output against a lower bound and the best makespan found
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import itertools
import math
import time
from collections.abc import Iterator
from fractions import Fraction

from approximation.binary_search import find_2approx_assignment
from approximation.graph_utils import compute_loads
from config_loader import load_config
from data_structures import INF, ScheduleEntry
from lorawan_toa import compute_cost_matrix, compute_toa_matrix
from packet_generator import create_machines, generate_packets
from validator.invariant_checker import check_schedule_validity


def naive_bruteforce_makespan(
    n: int, m: int,
    P: list[list[int]],
) -> tuple[int, list[int], float]:
    """Completely unpruned, exhaustive Brute-Force solver.

    Evaluates every feasible assignment in Pi_{i=0}^{n-1} {j : P[i][j] < INF}.
    Has zero heuristics, zero pruning, zero approximations.
    Used as the absolute mathematical ground truth to verify exactness.
    """
    t_start = time.time()
    feasible_choices = [[j for j in range(m) if P[i][j] < INF] for i in range(n)]

    # If any job has no feasible machine, instance is infeasible
    if any(len(choices) == 0 for choices in feasible_choices):
        return INF, [-1] * n, time.time() - t_start

    best_cmax = float("inf")
    best_assignment = [-1] * n

    for assignment in itertools.product(*feasible_choices):
        loads = [0] * m
        for i, j in enumerate(assignment):
            loads[j] += P[i][j]
        cmax = max(loads, default=0)
        if cmax < best_cmax:
            best_cmax = cmax
            best_assignment = list(assignment)

    elapsed = time.time() - t_start
    return best_cmax, best_assignment, elapsed


def theoretical_lower_bound(n: int, m: int, P: list[list[int]]) -> int:
    """Proven lower bound on OPT from three facts:

    1. Some machine runs the longest job: OPT >= max_i min_j P_ij.
    2. Jobs sharing an eligible machine set S need at least their total minimum
       airtime divided by |S|. This includes forced load on a single machine.
    3. Weighted capacity. Let a_i = min_j P_ij and r_j = max_i (a_i / P_ij).
       For any fractional assignment x with loads <= L:
         sum_i a_i = sum_ij x_ij a_i <= sum_ij x_ij P_ij r_j <= L sum_j r_j,
       so OPT >= sum_i a_i / sum_j r_j. Since r_j <= 1, this is at least W / m.

    Returns INF if a job has no usable machine.
    """
    if n == 0:
        return 0
    group_work = {}
    ratio = [Fraction(0)] * m
    total_min = 0
    lb = 0
    for i in range(n):
        finite = [j for j in range(m) if P[i][j] < INF]
        if not finite:
            return INF
        a_i = min(P[i][j] for j in finite)
        total_min += a_i
        lb = max(lb, a_i)
        eligible = tuple(finite)
        group_work[eligible] = group_work.get(eligible, 0) + a_i
        for j in finite:
            ratio[j] = max(ratio[j], Fraction(a_i, P[i][j]))
    capacity_bound = math.ceil(total_min / sum(ratio))
    # Jobs with the same eligible set must share only those machines.
    group_bound = max((work + len(group) - 1) // len(group) for group, work in group_work.items())
    return max(lb, group_bound, capacity_bound)


def compute_greedy_lpt_ub(n: int, m: int, P: list[list[int]]) -> tuple[int, list[int]]:
    """Fast LPT greedy heuristic to seed Branch-and-Bound with a tight upper bound."""
    min_toas = [min((P[i][j] for j in range(m) if P[i][j] < INF), default=INF) for i in range(n)]
    order = sorted(range(n), key=lambda i: min_toas[i], reverse=True)
    loads = [0] * m
    assignment = [-1] * n
    for i in order:
        feasible = [j for j in range(m) if P[i][j] < INF]
        if not feasible:
            return INF, [-1] * n
        best_j = min(feasible, key=lambda j: (loads[j] + P[i][j], loads[j]))
        loads[best_j] += P[i][best_j]
        assignment[i] = best_j
    return max(loads), assignment


def exact_optimal_makespan(
    n: int, m: int,
    P: list[list[int]],
    initial_ub: int = 10**9,
    time_limit_s: float = 120.0,
) -> tuple[int, list[int], float, bool]:
    """Branch-and-Bound solver for the OPT makespan.

    Returns (makespan, assignment, elapsed_s, proven). proven is False if the
    time limit stopped the search: the makespan is then only the best one found.

    Mathematical Invariants:
      1. If proven: returns min_alpha max_j sum_{i: alpha(i)=j} P[i][j].
      2. Admissible Pruning:
         - Capacity check: if loads[j] + P[i][j] >= best_cmax, prune.
           (Sound because processing times are non-negative, load cannot decrease).
         - Volume lower bound: if ceil((sum(loads) + rem_min_sum) / m) >= best_cmax, prune.
           (Sound because maximum load is >= average load).
         - Column signature symmetry breaking:
           Two machines j1, j2 with identical column vectors in P (P[i][j1] == P[i][j2] for all i)
           and identical current load (e.g. 0) are isomorphic. Branching on one is lossless.
    """
    t_start = time.monotonic()
    if n == 0:
        return 0, [], 0.0, True

    min_toas = []
    for i in range(n):
        finite = [P[i][j] for j in range(m) if P[i][j] < INF]
        if not finite:
            return INF, [-1] * n, time.monotonic() - t_start, True
        min_toas.append(min(finite))

    lb_all = theoretical_lower_bound(n, m, P)

    # Heavy-job-first ordering (LPT heuristic to tighten upper bounds fast)
    order = sorted(range(n), key=lambda i: min_toas[i], reverse=True)

    # Seed with greedy LPT upper bound
    greedy_ub, greedy_assign = compute_greedy_lpt_ub(n, m, P)
    # A numeric hint alone supplies no incumbent assignment.
    best_cmax = greedy_ub
    best_assignment = list(greedy_assign)

    # If greedy bound matches theoretical lower bound, it is 100% provably optimal!
    if best_cmax <= lb_all:
        return best_cmax, best_assignment, time.monotonic() - t_start, True

    curr_assignment = [-1] * n
    loads = [0] * m

    # Precompute suffix sums of minimum processing times for lower bounding
    rem_min_sum = [0] * (n + 1)
    for idx in range(n - 1, -1, -1):
        rem_min_sum[idx] = rem_min_sum[idx + 1] + min_toas[order[idx]]

    # Column signatures for lossless symmetry breaking
    col_sigs = [tuple(P[i][j] for i in range(n)) for j in range(m)]

    def branches(idx: int) -> Iterator[int]:
        if (sum(loads) + rem_min_sum[idx] + m - 1) // m >= best_cmax:
            return
        job = order[idx]
        seen_empty = set()
        for j in sorted(range(m), key=lambda j: loads[j] + P[job][j]):
            if P[job][j] >= INF or loads[j] + P[job][j] >= best_cmax:
                continue
            if loads[j] == 0:
                if col_sigs[j] in seen_empty:
                    continue
                seen_empty.add(col_sigs[j])
            yield j

    # One iterator per depth. Restore the parent's load when a subtree finishes.
    stack = [branches(0)]
    timed_out = False
    while stack and best_cmax > lb_all:
        if time.monotonic() - t_start >= time_limit_s:
            timed_out = True
            break
        depth = len(stack) - 1
        machine = next(stack[-1], None)
        if machine is None:
            stack.pop()
            if depth:
                parent = order[depth - 1]
                loads[curr_assignment[parent]] -= P[parent][curr_assignment[parent]]
            continue
        job = order[depth]
        curr_assignment[job] = machine
        loads[machine] += P[job][machine]
        if depth + 1 < n:
            stack.append(branches(depth + 1))
            continue
        makespan = max(loads)
        if makespan < best_cmax:
            best_cmax = makespan
            best_assignment = curr_assignment.copy()
        loads[machine] -= P[job][machine]
    elapsed = time.monotonic() - t_start
    return best_cmax, best_assignment, elapsed, not timed_out


def verify_bruteforce_soundness(num_trials: int = 25) -> bool:
    """Check that exact_optimal_makespan matches naive_bruteforce_makespan on
    randomized test instances. This is evidence, not a proof.
    """
    import random
    rng = random.Random(42)

    print("\n--- Verifying Exact Solver against Naive Brute Force (Ground Truth) ---")
    for trial in range(num_trials):
        n = rng.randint(3, 7)
        m = rng.randint(2, 4)
        P = [[rng.choice([10, 20, 30, 45, 60, INF]) for _ in range(m)] for _ in range(n)]
        # Ensure each job has at least one feasible machine
        for i in range(n):
            if all(P[i][j] == INF for j in range(m)):
                P[i][rng.randint(0, m - 1)] = rng.randint(10, 50)

        naive_opt, _, _ = naive_bruteforce_makespan(n, m, P)
        exact_opt, _, _, _ = exact_optimal_makespan(n, m, P)

        assert naive_opt == exact_opt, (
            f"MISMATCH in trial {trial}: naive={naive_opt}, exact={exact_opt}, P={P}"
        )

    print(f"  Passed {num_trials}/{num_trials} randomized trials with 100% exact match.")
    return True


def run_makespan_comparison_benchmark(config_path: str = "config.json") -> list[dict]:
    """Run empirical approximation ratio benchmark on multiple instance sizes."""
    config = load_config(config_path)
    machines = create_machines(config)
    all_packets = generate_packets(config, machines)
    m = len(machines)
    b = 1.0 + 1.0 / m

    sizes = [5, 8, 10, 12, 15, 18, 20]
    results = []

    print("=" * 80)
    print("  EMPIRICAL APPROXIMATION RATIO BENCHMARK (Exact OPT vs. 2-Approx)")
    print("=" * 80)
    print(f"{'N':>4} | {'Best (ms)':>10} | {'Time OPT':>10} | {'2-Approx (ms)':>14} | {'Time Approx':>12} | {'Ratio':>8} | {'<= 2.0?'} | Proven")
    print("-" * 80)

    for n in sorted({min(size, len(all_packets)) for size in sizes} - {0}):
        packets = all_packets[:n]
        P = compute_toa_matrix(packets, machines, config)
        C = compute_cost_matrix(P, m)

        # 2-Approximation
        t0 = time.time()
        alpha_approx, _w_star = find_2approx_assignment(
            n, m, P, C, b,
        )
        t_approx = time.time() - t0
        cmax_approx = max(compute_loads(n, m, P, alpha_approx))

        # Exact Brute Force / Branch & Bound
        opt_cmax, _alpha_opt, t_opt, proven = exact_optimal_makespan(
            n, m, P, initial_ub=cmax_approx + 1, time_limit_s=30.0,
        )
        upper = min(opt_cmax, cmax_approx)
        lower = upper if proven else theoretical_lower_bound(n, m, P)
        ratio_lower = cmax_approx / upper
        ratio_upper = cmax_approx / lower
        exact_ratio = ratio_lower if proven else None
        status = cmax_approx <= 2 * upper if proven else None

        ratio_text = f"{exact_ratio:.4f}" if proven else f"[{ratio_lower:.4f}, {ratio_upper:.4f}]"
        print(f"{n:4d} | {upper:10d} | {t_opt:9.4f}s | {cmax_approx:14d} | {t_approx:11.4f}s | {ratio_text} | {status if proven else 'unknown'} | {'yes' if proven else 'time limit'}")

        results.append({
            "n": n,
            "opt_makespan_ms": upper if proven else None,
            "incumbent_makespan_ms": upper,
            "lower_bound_ms": lower,
            "opt_time_s": round(t_opt, 4),
            "approx_makespan_ms": cmax_approx,
            "approx_time_s": round(t_approx, 4),
            "approx_ratio": exact_ratio,
            "ratio_lower_bound": ratio_lower,
            "ratio_upper_bound": ratio_upper,
            "opt_proven": proven,
            "guarantee_satisfied": status,
        })

    print("=" * 80)
    return results


def compare_scheduled_packets_opt(config_path: str = "config.json") -> dict:
    """Compare the configured schedule with a lower bound and the
    best makespan found for the scheduled packets on ALL machines.

    The 2-approximation bound holds against OPT of the Phase 1 candidates, so a
    ratio above 2 against this smaller set does not break it when packets dropped.
    """
    import json
    config = load_config(config_path)
    schedule_path = config.output.schedule_file
    if not os.path.exists(schedule_path):
        print(f"  {schedule_path} not found. Run main.py first.")
        return {}

    with open(schedule_path) as f:
        sched_data = json.load(f)

    machines = create_machines(config)
    packets = generate_packets(config, machines)
    m = len(machines)
    P_full = compute_toa_matrix(packets, machines, config)

    sched_entries = sched_data["schedule"]
    entries = [
        ScheduleEntry(e["packet_id"], e["machine_id"], e["start_time_ms"],
                      e["finish_time_ms"], e["deadline_ms"], e["deadline_met"],
                      e["sf"], e["channel"], e["release_time_ms"])
        for e in sched_entries
    ]
    check_schedule_validity(
        entries, machines, config.network.hypercycle_duration_ms,
        config.gateway.max_concurrent_demodulations, packets=packets,
        P_full=P_full, dropped_packet_ids=sched_data["dropped_packet_ids"],
    )
    scheduled_ids = sorted(e.packet_id for e in entries)
    n_sched = len(scheduled_ids)
    P_sched = [list(P_full[pid]) for pid in scheduled_ids]

    # Calculate actual machine load makespan from the schedule
    mach_loads = [0] * m
    for entry in entries:
        mach_loads[entry.machine_id] += entry.finish_time - entry.start_time
    sched_machine_makespan = max(mach_loads)

    lb = theoretical_lower_bound(n_sched, m, P_sched)
    best, _, _t_opt, proven = exact_optimal_makespan(n_sched, m, P_sched, time_limit_s=5.0)

    best = min(best, sched_machine_makespan)  # The checked schedule is an assignment witness.
    proven = proven or best == lb

    print("\n" + "=" * 80)
    print(f"  SCHEDULED PACKETS (N = {n_sched}) BOUND COMPARISON, {m} MACHINES")
    print("=" * 80)
    print(f"  Dropped Packets                 : {sched_data['num_dropped']}")
    print(f"  Lower Bound (LB)                : {lb} ms")
    print(f"  Best Makespan Found             : {best} ms ({'proven OPT' if proven else 'time limit, not proven'})")
    print(f"  Scheduler Machine Makespan      : {sched_machine_makespan} ms")
    print(f"  Timeline Makespan (Finish time) : {sched_data['makespan_ms']} ms")
    print(f"  Scheduler / LB                  : {sched_machine_makespan / lb if lb else None}")
    print(f"  Scheduler / Best Found          : {sched_machine_makespan / best if best else None}")
    print("=" * 80)
    return {
        "n_scheduled": n_sched,
        "lower_bound_ms": lb,
        "sched_machine_makespan_ms": sched_machine_makespan,
        "best_makespan_ms": best,
        "best_is_proven_opt": proven,
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    verify_bruteforce_soundness(25)
    run_makespan_comparison_benchmark()
    compare_scheduled_packets_opt()
