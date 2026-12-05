"""Deadline-constrained scheduling baselines for the LoRaWAN hypercycle."""

import bisect
import time
from collections.abc import Callable
from typing import Any

from data_structures import INF, Machine, Packet, ScheduleEntry, ScheduleResult
from segment_tree import SegmentTree


def _earliest_free_slot_on_machine(
    busy_intervals: list[tuple[int, int]],
    demod_tree: SegmentTree,
    rel: int,
    deadline: int,
    toa: int,
    H_ms: int,
    max_demod: int,
) -> tuple[int, int] | None:
    """Find the earliest machine slot satisfying these constraints.

    - start >= rel
    - finish = start + toa <= min(deadline, H_ms)
    - [start, finish) does not overlap any interval in busy_intervals
    - demod_tree occupancy < max_demod everywhere in [start, finish).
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
    packets: list[Packet],
    machines: list[Machine],
    P_full: list[list[int]],
    H_ms: int,
    max_demod: int = 8,
    packet_sort_key: Callable[[Packet], Any] | None = None,
    machine_order: list[int] | None = None,
    E_full: list[list[float]] | None = None,
    pick_earliest_completion: bool = True,
    next_fit: bool = False,
) -> ScheduleResult:
    """Core framework for physical-layer deadline-constrained heuristic baselines.

    Strictly guarantees:
      - s_i >= r_i (release time)
      - f_i <= min(D_i, H_ms) (hard deadline)
      - Single packet per machine (no intra-channel collision)
      - Omega(t) <= max_demod at all times t (gateway receiver capacity).
    """
    m = len(machines)
    demod_tree = SegmentTree(H_ms)
    busy_intervals: list[list[tuple[int, int]]] = [[] for _ in range(m)]

    if packet_sort_key:
        sorted_pkts = sorted(packets, key=packet_sort_key)
    else:
        sorted_pkts = list(packets)

    entries: list[ScheduleEntry] = []
    dropped_ids: list[int] = []

    cursor = 0
    fixed_order = range(m) if machine_order is None else machine_order
    for p in sorted_pkts:
        target_machines = (
            ((cursor + offset) % m for offset in range(m)) if next_fit else fixed_order
        )
        best_candidate: tuple[int, int, int] | None = (
            None  # (finish, start, machine_idx)
        )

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
                # Best Completion: evaluate all machines and pick earliest finish
                if best_candidate is None or f < best_candidate[0]:
                    best_candidate = (f, s, j)

        if best_candidate is not None:
            f, s, chosen_mach = best_candidate
            cursor = chosen_mach
            # Book slot on machine and demod tree
            bisect.insort(busy_intervals[chosen_mach], (s, f))
            demod_tree.range_add(s, f - 1, 1)

            mach = machines[chosen_mach]
            entries.append(
                ScheduleEntry(
                    packet_id=p.id,
                    machine_id=chosen_mach,
                    start_time=s,
                    finish_time=f,
                    deadline=p.deadline,
                    deadline_met=True,
                    sf=mach.sf,
                    channel=mach.channel,
                    release_time=p.release_time,
                ),
            )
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
    machine_loads = [
        sum(P_full[e.packet_id][e.machine_id] for e in entries if e.machine_id == j)
        for j in range(m)
    ]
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


def baseline_first_fit(
    packets: list[Packet],
    machines: list[Machine],
    P_full: list[list[int]],
    H_ms: int,
    max_demod: int = 8,
    E_full: list[list[float]] | None = None,
) -> ScheduleResult:
    """Assign packets in arrival order to the first machine meeting the deadline."""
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


def baseline_next_fit(
    packets: list[Packet],
    machines: list[Machine],
    P_full: list[list[int]],
    H_ms: int,
    max_demod: int = 8,
    E_full: list[list[float]] | None = None,
) -> ScheduleResult:
    """In arrival order, scan once from the last machine that accepted a packet."""
    return _run_deadline_baseline_scheduler(
        packets=packets,
        machines=machines,
        P_full=P_full,
        H_ms=H_ms,
        max_demod=max_demod,
        packet_sort_key=lambda p: (p.release_time, p.deadline, p.id),
        next_fit=True,
        pick_earliest_completion=False,
        E_full=E_full,
    )


def baseline_earliest_deadline_first(
    packets: list[Packet],
    machines: list[Machine],
    P_full: list[list[int]],
    H_ms: int,
    max_demod: int = 8,
    E_full: list[list[float]] | None = None,
) -> ScheduleResult:
    """Process packets by deadline and select the earliest completing machine."""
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


def baseline_smallest_sf_first(
    packets: list[Packet],
    machines: list[Machine],
    P_full: list[list[int]],
    H_ms: int,
    max_demod: int = 8,
    E_full: list[list[float]] | None = None,
) -> ScheduleResult:
    """Prefer lower spreading factors for lower airtime and energy."""
    m = len(machines)
    # Order machines by spreading factor ascending (SF7 first, then SF8...)
    sf_machine_order = sorted(
        range(m), key=lambda j: (machines[j].sf, machines[j].channel),
    )

    return _run_deadline_baseline_scheduler(
        packets=packets,
        machines=machines,
        P_full=P_full,
        H_ms=H_ms,
        max_demod=max_demod,
        packet_sort_key=lambda p: (p.deadline, p.release_time, p.id),
        machine_order=sf_machine_order,
        pick_earliest_completion=False,
        E_full=E_full,
    )


DEADLINE_CONSTRAINED_BASELINES = {
    "First-Fit (FF-Deadline)": baseline_first_fit,
    "Next-Fit (NF-Deadline)": baseline_next_fit,
    "Earliest Deadline First (EDF)": baseline_earliest_deadline_first,
    "Smallest SF First (SF-Greedy)": baseline_smallest_sf_first,
}


def run_all_deadline_baselines(
    packets: list[Packet],
    machines: list[Machine],
    P_full: list[list[int]],
    H_ms: int,
    max_demod: int = 8,
    E_full: list[list[float]] | None = None,
) -> dict[str, dict]:
    """Run the four deadline-constrained baselines and return their metrics."""
    results = {}
    for name, fn in DEADLINE_CONSTRAINED_BASELINES.items():
        t0 = time.perf_counter()
        res = fn(
            packets=packets,
            machines=machines,
            P_full=P_full,
            H_ms=H_ms,
            max_demod=max_demod,
            E_full=E_full,
        )
        runtime = time.perf_counter() - t0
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
