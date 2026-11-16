"""
Baseline Scheduling Algorithms for R||C_max Comparison

Implements four standard baseline heuristics from the scheduling literature
for comparison against the combinatorial 2-approximation algorithm.

Baselines:
  1. Random Assignment    — each job picks a random feasible machine (no collision model)
  2. Greedy Least-Loaded  — assign each job to the machine that finishes it first
  3. Min-Min              — Ibarra & Kim (1977); assigns easiest job first
  4. Max-Min              — Ibarra & Kim (1977); assigns hardest job first

All baselines operate on the same n×m ToA matrix P and return
(assignment, makespan) for direct comparison.
"""

import heapq
import random
import bisect
import time
from typing import List, Tuple, Optional, Any, Callable, Dict

from data_structures import Packet, Machine, ScheduleEntry, ScheduleResult, INF
from segment_tree import SegmentTree


def _feasible_machines(P: List[List[int]], i: int, m: int, w: Optional[int] = None) -> List[int]:
    """Return list of feasible machine indices for job i."""
    if w is None:
        return [j for j in range(m) if P[i][j] < INF]
    return [j for j in range(m) if P[i][j] <= w and P[i][j] < INF]


def _compute_makespan(n: int, m: int, P: List[List[int]], alpha: List[int]) -> int:
    """Compute makespan (max machine load) from assignment."""
    loads = [0] * m
    for i in range(n):
        loads[alpha[i]] += P[i][alpha[i]]
    return max(loads) if loads else 0


# ──────────────────────────────────────────────────────────────────────
# Baseline 1: Random Assignment
# ──────────────────────────────────────────────────────────────────────

def random_assignment(
    n: int, m: int,
    P: List[List[int]],
    seed: int = 42,
) -> Tuple[Optional[List[int]], int]:
    """
    Baseline 1: Random Assignment.

    Each job is assigned uniformly at random to one of its feasible machines.
    This is the assignment an uncoordinated network would make. It measures load
    only and does not model ALOHA collisions.

    Reference: Standard baseline in LoRaWAN scheduling literature.

    Parameters
    ----------
    n, m : int
        Number of jobs and machines.
    P : list[list[int]]
        n×m ToA matrix.
    seed : int
        Random seed for reproducibility.

    Returns
    -------
    (alpha, makespan) or (None, 0) if infeasible.
    """
    rng = random.Random(seed)
    alpha = []

    for i in range(n):
        feasible = _feasible_machines(P, i, m)
        if not feasible:
            return None, 0
        alpha.append(rng.choice(feasible))

    return alpha, _compute_makespan(n, m, P, alpha)


# ──────────────────────────────────────────────────────────────────────
# Baseline 2: Greedy Least-Loaded (List Scheduling)
# ──────────────────────────────────────────────────────────────────────

def greedy_least_loaded(
    n: int, m: int,
    P: List[List[int]],
) -> Tuple[Optional[List[int]], int]:
    """
    Baseline 2: Greedy Least-Loaded (List Scheduling).

    Processes jobs in input order. Each job goes to the feasible machine with
    the lowest load after adding it (earliest completion).

    Reference: Graham, R.L. "Bounds for certain multiprocessor anomalies",
               Bell System Technical Journal 45, 1966, pp. 1563-1581.

    Parameters
    ----------
    n, m : int
        Number of jobs and machines.
    P : list[list[int]]
        n×m ToA matrix.

    Returns
    -------
    (alpha, makespan) or (None, 0) if infeasible.
    """
    loads = [0] * m
    alpha = []

    for i in range(n):
        feasible = _feasible_machines(P, i, m)
        if not feasible:
            return None, 0

        # Pick the feasible machine with the earliest completion
        best_j = min(feasible, key=lambda j: (loads[j] + P[i][j], P[i][j], j))
        alpha.append(best_j)
        loads[best_j] += P[i][best_j]

    return alpha, max(loads)


# ──────────────────────────────────────────────────────────────────────
# Baselines 3 and 4: Min-Min / Max-Min
# ──────────────────────────────────────────────────────────────────────

def _best_completion_heuristic(
    n: int, m: int,
    P: List[List[int]],
    pick_largest: bool,
) -> Tuple[Optional[List[int]], int]:
    """
    Repeatedly assign one unassigned job to its minimum-completion-time machine.
    Picks the job whose minimum completion time is smallest (Min-Min) or largest
    (Max-Min). Assigning to a machine only changes the jobs that target it, so
    only those are recomputed.
    """
    sign = -1 if pick_largest else 1
    loads = [0] * m
    alpha = [-1] * n
    assigned = [False] * n

    best_mach = [0] * n
    best_ct = [INF] * n
    machine_jobs = [set() for _ in range(m)]

    # Initial best machine and completion time for each job
    for i in range(n):
        b_j = -1
        b_ct = INF
        for j in range(m):
            if P[i][j] < b_ct:
                b_ct = P[i][j]
                b_j = j
        if b_j == -1:
            return None, 0
        best_mach[i] = b_j
        best_ct[i] = b_ct
        machine_jobs[b_j].add(i)

    # Max-Min breaks ties toward the longer job; Min-Min toward the lower job id.
    def heap_key(i: int) -> tuple:
        tie = -P[i][best_mach[i]] if pick_largest else 0
        return (sign * best_ct[i], tie, i, best_mach[i])

    heap = [heap_key(i) for i in range(n)]
    heapq.heapify(heap)

    remaining = n
    while remaining > 0:
        signed_ct, _, job, mach = heapq.heappop(heap)
        if assigned[job] or sign * signed_ct != best_ct[job] or mach != best_mach[job]:
            continue

        alpha[job] = mach
        loads[mach] += P[job][mach]
        assigned[job] = True
        remaining -= 1
        machine_jobs[mach].discard(job)

        # Only update unassigned jobs that were targeting 'mach'
        affected = list(machine_jobs[mach])
        machine_jobs[mach].clear()

        for i in affected:
            b_j = -1
            b_ct = INF
            for j in range(m):
                if P[i][j] < INF:
                    c = loads[j] + P[i][j]
                    if c < b_ct or (c == b_ct and P[i][j] < P[i][b_j]):
                        b_ct = c
                        b_j = j
            best_mach[i] = b_j
            best_ct[i] = b_ct
            machine_jobs[b_j].add(i)
            heapq.heappush(heap, heap_key(i))

    return alpha, max(loads)


def min_min(
    n: int, m: int,
    P: List[List[int]],
) -> Tuple[Optional[List[int]], int]:
    """
    Baseline 3: Min-Min. Assigns the job with the smallest minimum completion time.

    Reference: Ibarra, O.H. & Kim, C.E., Journal of the ACM 24(2), 1977, pp. 280-289;
    Braun et al., JPDC 61(6), 2001, pp. 810-837.

    Returns (alpha, makespan) or (None, 0) if infeasible.
    """
    return _best_completion_heuristic(n, m, P, pick_largest=False)


def max_min(
    n: int, m: int,
    P: List[List[int]],
) -> Tuple[Optional[List[int]], int]:
    """
    Baseline 4: Max-Min. Assigns the job with the largest minimum completion time.

    Reference: Ibarra, O.H. & Kim, C.E., Journal of the ACM 24(2), 1977, pp. 280-289.

    Returns (alpha, makespan) or (None, 0) if infeasible.
    """
    return _best_completion_heuristic(n, m, P, pick_largest=True)


# ──────────────────────────────────────────────────────────────────────
# Summary runner
# ──────────────────────────────────────────────────────────────────────

ALL_BASELINES = {
    "Random Assignment": random_assignment,
    "Greedy Least-Loaded": greedy_least_loaded,
    "Min-Min": min_min,
    "Max-Min": max_min,
}


def run_all_baselines(
    n: int, m: int,
    P: List[List[int]],
    seed: int = 42,
) -> dict:
    """
    Run all four baselines and return results.

    Returns dict: name -> {"alpha": list, "makespan": int, "feasible": bool}
    """
    results = {}

    for name, fn in ALL_BASELINES.items():
        if name == "Random Assignment":
            alpha, makespan = fn(n, m, P, seed=seed)
        else:
            alpha, makespan = fn(n, m, P)

        results[name] = {
            "alpha": alpha,
            "makespan": makespan,
            "feasible": alpha is not None,
        }

    return results


# ──────────────────────────────────────────────────────────────────────
# Deadline-Constrained Real-Time Baselines (Hardware & Demod Enforced)
# ──────────────────────────────────────────────────────────────────────

def _earliest_free_slot_on_machine(
    busy_intervals: List[Tuple[int, int]],
    demod_tree: SegmentTree,
    rel: int,
    deadline: int,
    toa: int,
    H_ms: int,
    max_demod: int,
) -> Optional[Tuple[int, int]]:
    """
    Finds the earliest (start, finish) slot on a machine such that:
      - start >= rel
      - finish = start + toa <= min(deadline, H_ms)
      - [start, finish) does not overlap any interval in busy_intervals
      - demod_tree occupancy < max_demod everywhere in [start, finish)
    """
    latest_finish = min(deadline, H_ms)
    if rel + toa > latest_finish:
        return None

    cur_start = rel
    idx = 0
    num_busy = len(busy_intervals)

    # Fast forward past busy intervals ending before cur_start
    while idx < num_busy and busy_intervals[idx][1] <= cur_start:
        idx += 1

    while cur_start + toa <= latest_finish:
        if idx < num_busy:
            b_start, b_end = busy_intervals[idx]
            if cur_start < b_start:
                gap_limit = min(b_start, latest_finish)
                s = cur_start
                while s + toa <= gap_limit:
                    last_full = demod_tree.last_at_least(s, s + toa - 1, max_demod)
                    if last_full < 0:
                        return (s, s + toa)
                    s = last_full + 1
                cur_start = max(b_end, s)
                idx += 1
            else:
                cur_start = max(cur_start, b_end)
                idx += 1
        else:
            s = cur_start
            while s + toa <= latest_finish:
                last_full = demod_tree.last_at_least(s, s + toa - 1, max_demod)
                if last_full < 0:
                    return (s, s + toa)
                s = last_full + 1
            return None

    return None


def _run_deadline_baseline_scheduler(
    packets: List[Packet],
    machines: List[Machine],
    P_full: Any,
    H_ms: int,
    max_demod: int = 8,
    packet_sort_key: Optional[Callable[[Packet], Any]] = None,
    machine_order_fn: Optional[Callable[[Packet], List[int]]] = None,
    E_full: Optional[List[List[float]]] = None,
    pick_earliest_completion: bool = True,
) -> ScheduleResult:
    """
    Core framework for physical-layer deadline-constrained heuristic baselines.
    Strictly guarantees:
      - s_i >= r_i (release time)
      - f_i <= min(D_i, H_ms) (hard deadline)
      - Single packet per machine (no intra-channel collision)
      - Omega(t) <= max_demod at all times t (gateway receiver capacity)
    """
    m = len(machines)
    demod_tree = SegmentTree(H_ms)
    busy_intervals: List[List[Tuple[int, int]]] = [[] for _ in range(m)]

    if packet_sort_key:
        sorted_pkts = sorted(packets, key=packet_sort_key)
    else:
        sorted_pkts = list(packets)

    entries: List[ScheduleEntry] = []
    dropped_ids: List[int] = []

    for p in sorted_pkts:
        target_machines = machine_order_fn(p) if machine_order_fn else list(range(m))
        best_candidate: Optional[Tuple[int, int, int]] = None  # (finish, start, machine_idx)

        for j in target_machines:
            toa = P_full[p.id][j]
            if toa >= INF:
                continue

            slot = _earliest_free_slot_on_machine(
                busy_intervals=busy_intervals[j],
                demod_tree=demod_tree,
                rel=p.release_time,
                deadline=p.deadline,
                toa=toa,
                H_ms=H_ms,
                max_demod=max_demod,
            )

            if slot is not None:
                s, f = slot
                if not pick_earliest_completion:
                    # First Fit: accept first working machine
                    best_candidate = (f, s, j)
                    break
                else:
                    # Best Completion: evaluate all machines and pick earliest finish
                    if best_candidate is None or f < best_candidate[0]:
                        best_candidate = (f, s, j)

        if best_candidate is not None:
            f, s, chosen_mach = best_candidate
            # Book slot on machine and demod tree
            bisect.insort(busy_intervals[chosen_mach], (s, f))
            demod_tree.range_add(s, f - 1, 1)

            mach = machines[chosen_mach]
            entries.append(ScheduleEntry(
                packet_id=p.id,
                machine_id=chosen_mach,
                start_time=s,
                finish_time=f,
                deadline=p.deadline,
                deadline_met=True,
                sf=mach.sf,
                channel=mach.channel,
                release_time=p.release_time,
            ))
        else:
            dropped_ids.append(p.id)

    total_energy_mj = 0.0
    if E_full is not None:
        total_energy_mj = sum(
            E_full[e.packet_id][e.machine_id]
            for e in entries
            if 0 <= e.machine_id < m and E_full[e.packet_id][e.machine_id] < INF
        )

    makespan = max((e.finish_time for e in entries), default=0)
    machine_loads = [sum(P_full[e.packet_id][e.machine_id] for e in entries if e.machine_id == j) for j in range(m)]
    machine_makespan = max(machine_loads) if machine_loads else 0

    return ScheduleResult(
        entries=entries,
        dropped_packet_ids=dropped_ids,
        makespan_ms=makespan,
        machine_makespan_ms=machine_makespan,
        approx_ratio_w=0,
        feasible=(len(dropped_ids) == 0),
        energy_stats={
            "scheduled_energy_mj": round(total_energy_mj, 3),
            "total_packets": len(packets),
            "scheduled_count": len(entries),
            "dropped_count": len(dropped_ids),
            "pdr_pct": round(100.0 * len(entries) / max(1, len(packets)), 2),
        },
        phase1_packet_ids=[e.packet_id for e in entries],
    )


# 1. First-Fit with Deadlines (FF-Deadline)
def baseline_first_fit(
    packets: List[Packet],
    machines: List[Machine],
    P_full: Any,
    H_ms: int,
    max_demod: int = 8,
    E_full: Optional[List[List[float]]] = None,
) -> ScheduleResult:
    """First-Fit: Takes packets in arrival order, assigns each to the first machine meeting deadline."""
    return _run_deadline_baseline_scheduler(
        packets=packets,
        machines=machines,
        P_full=P_full,
        H_ms=H_ms,
        max_demod=max_demod,
        packet_sort_key=lambda p: (p.release_time, p.deadline, p.id),
        pick_earliest_completion=False,
        E_full=E_full,
    )


# 2. Earliest Deadline First (EDF-Baseline)
def baseline_earliest_deadline_first(
    packets: List[Packet],
    machines: List[Machine],
    P_full: Any,
    H_ms: int,
    max_demod: int = 8,
    E_full: Optional[List[List[float]]] = None,
) -> ScheduleResult:
    """Earliest Deadline First: Sorts packets by deadline, assigns each to the earliest completing machine."""
    return _run_deadline_baseline_scheduler(
        packets=packets,
        machines=machines,
        P_full=P_full,
        H_ms=H_ms,
        max_demod=max_demod,
        packet_sort_key=lambda p: (p.deadline, p.release_time, p.id),
        pick_earliest_completion=True,
        E_full=E_full,
    )


# 3. Largest Time First (LTF / LPT with Deadlines)
def baseline_largest_time_first(
    packets: List[Packet],
    machines: List[Machine],
    P_full: Any,
    H_ms: int,
    max_demod: int = 8,
    E_full: Optional[List[List[float]]] = None,
) -> ScheduleResult:
    """Largest Time First: Prioritizes packets with largest transmission times (longest ToA first)."""
    m = len(machines)
    def rep_toa(p: Packet) -> int:
        finite = [P_full[p.id][j] for j in range(m) if P_full[p.id][j] < INF]
        return max(finite) if finite else 0

    return _run_deadline_baseline_scheduler(
        packets=packets,
        machines=machines,
        P_full=P_full,
        H_ms=H_ms,
        max_demod=max_demod,
        packet_sort_key=lambda p: (-rep_toa(p), p.deadline, p.id),
        pick_earliest_completion=True,
        E_full=E_full,
    )


# 4. Shortest Time First (STF / SPT with Deadlines)
def baseline_shortest_time_first(
    packets: List[Packet],
    machines: List[Machine],
    P_full: Any,
    H_ms: int,
    max_demod: int = 8,
    E_full: Optional[List[List[float]]] = None,
) -> ScheduleResult:
    """Shortest Time First: Prioritizes packets with shortest transmission times (shortest ToA first)."""
    m = len(machines)
    def min_toa(p: Packet) -> int:
        finite = [P_full[p.id][j] for j in range(m) if P_full[p.id][j] < INF]
        return min(finite) if finite else INF

    return _run_deadline_baseline_scheduler(
        packets=packets,
        machines=machines,
        P_full=P_full,
        H_ms=H_ms,
        max_demod=max_demod,
        packet_sort_key=lambda p: (min_toa(p), p.deadline, p.id),
        pick_earliest_completion=True,
        E_full=E_full,
    )


# 5. Smallest Spreading Factor First (SF-Greedy with Deadlines)
def baseline_smallest_sf_first(
    packets: List[Packet],
    machines: List[Machine],
    P_full: Any,
    H_ms: int,
    max_demod: int = 8,
    E_full: Optional[List[List[float]]] = None,
) -> ScheduleResult:
    """Smallest SF First: Prioritizes lower Spreading Factors (SF7 -> SF12) for lower airtime and energy."""
    m = len(machines)
    # Order machines by spreading factor ascending (SF7 first, then SF8...)
    sf_machine_order = sorted(range(m), key=lambda j: (machines[j].sf, machines[j].channel))

    return _run_deadline_baseline_scheduler(
        packets=packets,
        machines=machines,
        P_full=P_full,
        H_ms=H_ms,
        max_demod=max_demod,
        packet_sort_key=lambda p: (p.deadline, p.release_time, p.id),
        machine_order_fn=lambda p: sf_machine_order,
        pick_earliest_completion=False,
        E_full=E_full,
    )


DEADLINE_CONSTRAINED_BASELINES = {
    "First-Fit (FF-Deadline)": baseline_first_fit,
    "Earliest Deadline First (EDF)": baseline_earliest_deadline_first,
    "Largest Time First (LTF / LPT)": baseline_largest_time_first,
    "Shortest Time First (STF / SPT)": baseline_shortest_time_first,
    "Smallest SF First (SF-Greedy)": baseline_smallest_sf_first,
}


def run_all_deadline_baselines(
    packets: List[Packet],
    machines: List[Machine],
    P_full: Any,
    H_ms: int,
    max_demod: int = 8,
    E_full: Optional[List[List[float]]] = None,
) -> Dict[str, dict]:
    """
    Executes the 5 deadline-constrained baselines and returns comprehensive metrics.
    """
    results = {}
    for name, fn in DEADLINE_CONSTRAINED_BASELINES.items():
        t0 = time.time()
        res = fn(
            packets=packets,
            machines=machines,
            P_full=P_full,
            H_ms=H_ms,
            max_demod=max_demod,
            E_full=E_full,
        )
        runtime = time.time() - t0
        results[name] = {
            "result": res,
            "scheduled_count": len(res.entries),
            "dropped_count": len(res.dropped_packet_ids),
            "pdr_pct": round(100.0 * len(res.entries) / max(1, len(packets)), 2),
            "makespan_ms": res.makespan_ms,
            "machine_makespan_ms": res.machine_makespan_ms,
            "energy_mj": res.energy_stats.get("scheduled_energy_mj", 0.0),
            "runtime_s": round(runtime, 4),
        }
    return results

