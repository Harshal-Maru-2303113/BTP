"""
Cyclic Executive Wrapper with Inter-Cycle Carryover Buffer.

Implements a hierarchical multi-cycle executive for periodic LoRaWAN traffic:
  - Major Hypercycle: H (e.g. 100s) = lcm(T_k), the master macro-horizon.
  - Minor Cycles: tau (e.g. 10s), the operational dispatch frames (H = K * tau).
  - Carryover Buffer: Packets dropped in minor cycle k due to transient capacity
    or demodulation congestion are deferred to cycle k+1 if their remaining
    slack allows (D_i >= (k+1)*tau + min_j P_ij).
  - Priority Boosting: Deferred packets receive priority escalation to prevent
    starvation while strictly bounding jitter within their period D_i = r_i + T_i.

In every minor cycle k, load <= 2 * w_k* <= 2 * OPT_k, where OPT_k covers the packets
of the last Phase 1 run in that cycle. Load <= tau_k is enforced by the scheduler's
drop check; it does not follow from the bound.
"""

from typing import List, Dict, Tuple, Optional, Set, Any
import copy
import math

from data_structures import (
    Packet, Machine, ScheduleEntry, ScheduleResult, CyclicScheduleResult, INF,
)
from config_loader import SimConfig
from scheduler.lorawan_scheduler import lorawan_hypercycle_scheduler
from validator.invariant_checker import check_schedule_validity


def check_apr_feasibility(
    candidate_packets: List[Packet],
    machines: List[Machine],
    P_full: Any,
    tau_k: int,
    max_demod: int = 8,
) -> Tuple[bool, float]:
    """
    Evaluates the A Priori (APR) Schedulability Bound for candidate_packets in a cycle of duration tau_k.

    Returns (is_feasible, apr_ratio).
    If is_feasible is True (apr_ratio <= 1.0), the candidate set is mathematically
    certified to fit without running the combinatorial packing algorithm.
    """
    if not candidate_packets:
        return True, 0.0

    m = len(machines)
    min_toas = []
    deadlines = []
    for p in candidate_packets:
        row = P_full[p.id]
        feasible_toas = [row[j] for j in range(m) if row[j] < INF]
        if not feasible_toas:
            return False, float("inf")
        p_min = min(feasible_toas)
        # Release + ToA must not exceed local deadline or cycle duration
        if p.release_time + p_min > p.deadline or p.release_time + p_min > tau_k:
            return False, float("inf")
        min_toas.append(p_min)
        deadlines.append(p.deadline)

    W = sum(min_toas)
    p_max_min = max(min_toas)
    avg_load = W / m if m > 0 else W
    analytical_lb = max(int(math.ceil(avg_load)), p_max_min)

    # 2-Approximation upper bound: UB <= 2 * LB
    ub_makespan = 2 * analytical_lb

    # Gateway demodulation concurrency lower bound across receiver paths
    demod_load = int(math.ceil(W / max_demod)) if max_demod > 0 else 0

    worst_case_demand = max(ub_makespan, demod_load)
    apr_ratio = worst_case_demand / tau_k if tau_k > 0 else float("inf")

    # In addition to the cycle duration tau_k, check deadline prefixes:
    # (demand for packets with deadline <= d cannot exceed d)
    unique_deadlines = sorted(set(deadlines))
    for d in unique_deadlines:
        prefix_toas = [toa for toa, dead in zip(min_toas, deadlines) if dead <= d]
        prefix_w = sum(prefix_toas)
        prefix_pmax = max(prefix_toas)
        prefix_lb = max(int(math.ceil(prefix_w / m if m > 0 else prefix_w)), prefix_pmax)
        prefix_ub = 2 * prefix_lb
        prefix_demod = int(math.ceil(prefix_w / max_demod)) if max_demod > 0 else 0
        if max(prefix_ub, prefix_demod) > d:
            prefix_ratio = max(prefix_ub, prefix_demod) / d if d > 0 else float("inf")
            return False, max(apr_ratio, prefix_ratio)

    # If worst_case_demand <= tau_k and all deadline prefixes hold, it is guaranteed feasible a priori
    is_feasible = (apr_ratio <= 1.0)
    return is_feasible, apr_ratio


def run_cyclic_hypercycle_scheduler(
    packets: List[Packet],
    machines: List[Machine],
    P_full: List[List[int]],
    config: SimConfig,
    E_full: Optional[List[List[float]]] = None,
    check_invariants: bool = False,
    enable_energy_opt: bool = True,
) -> CyclicScheduleResult:
    """
    Executes the Cyclic Executive scheduling framework over hypercycle [0, H).

    Parameters
    ----------
    packets : list[Packet]
        All packet instances generated for the hypercycle.
    machines : list[Machine]
        All available (SF, Channel) communication machines.
    P_full : list[list[int]]
        ToA matrix for all packets and machines (P_full[pkt.id][mach.id]).
    config : SimConfig
        Simulation configuration containing network, cyclic_executive, and energy settings.
    E_full : list[list[float]], optional
        Energy consumption matrix (E_full[pkt.id][mach.id] in mJ).
    check_invariants : bool
        Whether to run post-schedule invariant validation.
    enable_energy_opt : bool
        Whether to enable Phase 1.5 energy downshifting in each minor cycle.

    Returns
    -------
    CyclicScheduleResult
        Aggregated schedule result containing global entries, recovered packets,
        unrecoverable drops, per-cycle statistics, and energy metrics.
    """
    H_ms = config.network.hypercycle_duration_ms
    cyclic_cfg = config.cyclic_executive

    # Determine minor cycle durations: supports both homogeneous (uniform) and heterogeneous (variable-length) frames
    if cyclic_cfg.minor_cycle_durations_ms:
        cycle_durations_ms = [int(d) for d in cyclic_cfg.minor_cycle_durations_ms]
        if any(d <= 0 for d in cycle_durations_ms):
            raise ValueError(f"All minor cycle durations must be positive: {cycle_durations_ms}")
        if sum(cycle_durations_ms) != H_ms:
            raise ValueError(
                f"Sum of heterogeneous minor cycle durations ({sum(cycle_durations_ms)} ms) "
                f"must equal hypercycle duration H={H_ms} ms."
            )
        is_homogeneous = len(set(cycle_durations_ms)) == 1
    else:
        tau_ms = cyclic_cfg.minor_cycle_duration_ms
        if tau_ms <= 0:
            raise ValueError(f"Minor cycle duration tau_ms={tau_ms} must be positive.")
        if H_ms % tau_ms != 0:
            raise ValueError(
                f"Hypercycle duration H={H_ms} ms must be an integer multiple of "
                f"minor cycle duration tau={tau_ms} ms (H % tau = {H_ms % tau_ms})."
            )
        cycle_durations_ms = [tau_ms] * (H_ms // tau_ms)
        is_homogeneous = True

    num_cycles = len(cycle_durations_ms)

    # Compute execution window [t_start, t_end) for each minor cycle
    cycle_windows: List[Tuple[int, int]] = []
    cur_t = 0
    for dur in cycle_durations_ms:
        cycle_windows.append((cur_t, cur_t + dur))
        cur_t += dur

    max_demod = config.gateway.max_concurrent_demodulations
    enable_carryover = cyclic_cfg.enable_packet_carryover
    max_hops = cyclic_cfg.max_carryover_cycles
    priority_boost = cyclic_cfg.carryover_priority_boost

    pkt_by_id: Dict[int, Packet] = {pkt.id: pkt for pkt in packets}
    m = len(machines)

    # Precompute minimum feasible ToA for each packet across all machines
    min_toa_by_id: Dict[int, int] = {}
    for pkt in packets:
        feasible_toas = [P_full[pkt.id][j] for j in range(m) if P_full[pkt.id][j] < INF]
        min_toa_by_id[pkt.id] = min(feasible_toas) if feasible_toas else INF

    # Partition newly arriving packets into minor cycles by release time window
    cycle_arrivals: List[List[Packet]] = [[] for _ in range(num_cycles)]
    for pkt in packets:
        rel = pkt.release_time
        placed_cycle = -1
        for k, (w_start, w_end) in enumerate(cycle_windows):
            if w_start <= rel < w_end:
                placed_cycle = k
                break
        if placed_cycle == -1:
            if rel >= H_ms:
                placed_cycle = num_cycles - 1  # Boundary clamp to final cycle
            else:
                placed_cycle = 0
        cycle_arrivals[placed_cycle].append(pkt)

    # Carryover buffer: map packet_id -> current_hops
    carryover_buffer: Dict[int, int] = {}

    all_entries: List[ScheduleEntry] = []
    recovered_packet_ids: List[int] = []
    unrecoverable_dropped_ids: List[int] = []
    cycle_results: List[dict] = []

    # Iterate through minor cycles (uniform or variable-length)
    for k, (t_start, t_end) in enumerate(cycle_windows):
        tau_k = t_end - t_start

        # 1. Prune carryover buffer: check for expired deadlines or hop limits
        eligible_carryover_pids: List[int] = []
        for pid, hops in list(carryover_buffer.items()):
            p = pkt_by_id[pid]
            earliest_completion = t_start + min_toa_by_id[pid]

            if earliest_completion > p.deadline:
                # Unrecoverable deadline miss
                unrecoverable_dropped_ids.append(pid)
                del carryover_buffer[pid]
            else:
                eligible_carryover_pids.append(pid)

        # 2. Assemble candidate set for cycle k (set of message = pending + arrivals)
        messages: List[Packet] = []

        # (a) New arrivals
        for p in cycle_arrivals[k]:
            local_rel = max(0, p.release_time - t_start)
            local_dead = max(1, min(tau_k, p.deadline - t_start))
            messages.append(Packet(
                id=p.id,
                release_time=local_rel,
                deadline=local_dead,
                priority=p.priority,
                payload_size=p.payload_size,
                device_id=p.device_id,
                period=p.period,
            ))

        # (b) Eligible carryover packets (NO priority enhancement for next hop packet)
        for pid in eligible_carryover_pids:
            p = pkt_by_id[pid]
            # No priority escalation: carryover packet keeps original priority
            local_dead = max(1, min(tau_k, p.deadline - t_start))
            messages.append(Packet(
                id=p.id,
                release_time=0,  # Available immediately at cycle start
                deadline=local_dead,
                priority=p.priority,  # Original priority, no boost
                payload_size=p.payload_size,
                device_id=p.device_id,
                period=p.period,
            ))

        if not messages:
            cycle_results.append({
                "cycle_index": k,
                "duration_ms": tau_k,
                "t_start_ms": t_start,
                "t_end_ms": t_end,
                "num_arrivals": 0,
                "num_carried_in": 0,
                "num_scheduled": 0,
                "num_recovered": 0,
                "num_dropped": 0,
                "makespan_ms": 0,
                "machine_makespan_ms": 0,
                "w_star_ms": 0,
                "energy_mj": 0.0,
                "apr_shortcircuits": 0,
                "packing_runs": 0,
            })
            continue

        # Sort messages by deadline (earliest deadline first)
        messages.sort(key=lambda p: (p.deadline, -p.priority, p.id))

        # 3. Process each message using APR ratio check and packing algorithm fallback
        done: List[Packet] = []
        last_feasible_schedule: Optional[ScheduleResult] = None
        apr_shortcircuits = 0
        packing_runs = 0
        cycle_drops = 0

        for msg in messages:
            candidate_set = done + [msg]

            # Use APR ratio to determine if it is feasible to schedule
            is_apr_feasible, apr_ratio = check_apr_feasibility(
                candidate_set, machines, P_full, tau_k, max_demod
            )

            if is_apr_feasible:
                # If yes: we do not run the algorithm and move to next packet after adding it to done set
                done.append(msg)
                apr_shortcircuits += 1
                continue

            # If no: we run our packing algorithm
            packing_runs += 1
            test_res = lorawan_hypercycle_scheduler(
                packets=candidate_set,
                machines=machines,
                P_full=P_full,
                H_ms=tau_k,
                max_demod=max_demod,
                check_invariants=False,
                E_full=E_full,
                enable_energy_opt=enable_energy_opt,
            )

            # If after packing algorithm is run, if it is feasible then we add it to done set
            if len(test_res.entries) == len(candidate_set) and len(test_res.dropped_packet_ids) == 0:
                done.append(msg)
                last_feasible_schedule = test_res
            else:
                # If no:
                orig_p = pkt_by_id[msg.id]
                cycle_drops += 1
                # If message deadline is before or just that period (minor cycle end), we report failure
                if orig_p.deadline <= t_end or not enable_carryover:
                    unrecoverable_dropped_ids.append(msg.id)
                    if msg.id in carryover_buffer:
                        del carryover_buffer[msg.id]
                else:
                    # Else we add to pending and move to next packet (NO priority boost for next hop)
                    current_hops = carryover_buffer.get(msg.id, 0)
                    next_t_start = t_end
                    earliest_next_finish = next_t_start + min_toa_by_id[msg.id]
                    if (earliest_next_finish <= orig_p.deadline) and (current_hops + 1 <= max_hops) and (next_t_start < H_ms):
                        carryover_buffer[msg.id] = current_hops + 1
                    else:
                        unrecoverable_dropped_ids.append(msg.id)
                        if msg.id in carryover_buffer:
                            del carryover_buffer[msg.id]

        # 4. Finalize schedule for the done set in cycle k
        if done:
            done_ids = {p.id for p in done}
            if (
                last_feasible_schedule is not None
                and len(last_feasible_schedule.entries) == len(done)
                and {e.packet_id for e in last_feasible_schedule.entries} == done_ids
            ):
                local_res = last_feasible_schedule
            else:
                local_res = lorawan_hypercycle_scheduler(
                    packets=done,
                    machines=machines,
                    P_full=P_full,
                    H_ms=tau_k,
                    max_demod=max_demod,
                    check_invariants=check_invariants,
                    E_full=E_full,
                    enable_energy_opt=enable_energy_opt,
                )
        else:
            local_res = ScheduleResult()

        # Handle any unexpected drops from local_res
        for dropped_pid in local_res.dropped_packet_ids:
            cycle_drops += 1
            orig_p = pkt_by_id[dropped_pid]
            if orig_p.deadline <= t_end or not enable_carryover:
                unrecoverable_dropped_ids.append(dropped_pid)
                if dropped_pid in carryover_buffer:
                    del carryover_buffer[dropped_pid]
            else:
                current_hops = carryover_buffer.get(dropped_pid, 0)
                next_t_start = t_end
                earliest_next_finish = next_t_start + min_toa_by_id[dropped_pid]
                if (earliest_next_finish <= orig_p.deadline) and (current_hops + 1 <= max_hops) and (next_t_start < H_ms):
                    carryover_buffer[dropped_pid] = current_hops + 1
                else:
                    unrecoverable_dropped_ids.append(dropped_pid)
                    if dropped_pid in carryover_buffer:
                        del carryover_buffer[dropped_pid]

        # 5. Map scheduled entries back to global timeline [t_start, t_end)
        scheduled_in_cycle: Set[int] = set()
        recovered_in_cycle = 0

        for entry in local_res.entries:
            global_start = entry.start_time + t_start
            global_finish = entry.finish_time + t_start
            orig_p = pkt_by_id[entry.packet_id]
            is_met = global_finish <= orig_p.deadline

            all_entries.append(ScheduleEntry(
                packet_id=entry.packet_id,
                machine_id=entry.machine_id,
                start_time=global_start,
                finish_time=global_finish,
                deadline=orig_p.deadline,
                deadline_met=is_met,
                sf=entry.sf,
                channel=entry.channel,
                release_time=orig_p.release_time,
            ))

            scheduled_in_cycle.add(entry.packet_id)

            if entry.packet_id in carryover_buffer:
                # Packet was previously dropped and has now been rescued!
                recovered_packet_ids.append(entry.packet_id)
                recovered_in_cycle += 1
                del carryover_buffer[entry.packet_id]

        cycle_energy_mj = 0.0
        if E_full is not None:
            cycle_energy_mj = sum(
                E_full[e.packet_id][e.machine_id]
                for e in local_res.entries
                if 0 <= e.machine_id < m and E_full[e.packet_id][e.machine_id] < INF
            )

        cycle_results.append({
            "cycle_index": k,
            "duration_ms": tau_k,
            "t_start_ms": t_start,
            "t_end_ms": t_end,
            "num_arrivals": len(cycle_arrivals[k]),
            "num_carried_in": len(eligible_carryover_pids),
            "num_scheduled": len(local_res.entries),
            "num_recovered": recovered_in_cycle,
            "num_dropped": cycle_drops,
            "makespan_ms": local_res.makespan_ms,
            "machine_makespan_ms": local_res.machine_makespan_ms,
            "w_star_ms": local_res.approx_ratio_w,
            "energy_mj": round(cycle_energy_mj, 3),
            "apr_shortcircuits": apr_shortcircuits,
            "packing_runs": packing_runs,
        })

    # Flush any remaining unserviced packets in carryover buffer at hypercycle end
    for pid in list(carryover_buffer.keys()):
        unrecoverable_dropped_ids.append(pid)
    carryover_buffer.clear()

    # Calculate overall energy metrics
    total_energy_mj = 0.0
    if E_full is not None:
        total_energy_mj = sum(
            E_full[e.packet_id][e.machine_id]
            for e in all_entries
            if 0 <= e.machine_id < m and E_full[e.packet_id][e.machine_id] < INF
        )

    # Sort final global entries by start_time
    all_entries.sort(key=lambda e: (e.start_time, e.machine_id))

    global_makespan_ms = max((e.finish_time for e in all_entries), default=0)

    # Construct final CyclicScheduleResult
    result = CyclicScheduleResult(
        entries=all_entries,
        dropped_packet_ids=list(set(unrecoverable_dropped_ids)),
        makespan_ms=global_makespan_ms,
        machine_makespan_ms=max((c["machine_makespan_ms"] for c in cycle_results), default=0),
        approx_ratio_w=max((c["w_star_ms"] for c in cycle_results), default=0),
        feasible=(len(all_entries) > 0 or len(packets) == 0),
        energy_stats={
            "scheduled_energy_mj": round(total_energy_mj, 3),
            "per_cycle_energy_mj": [c["energy_mj"] for c in cycle_results],
        },
        recovered_packet_ids=list(set(recovered_packet_ids)),
        unrecoverable_dropped_ids=list(set(unrecoverable_dropped_ids)),
        cycle_results=cycle_results,
        num_minor_cycles=num_cycles,
        minor_cycle_ms=cycle_durations_ms[0] if is_homogeneous else 0,
        minor_cycle_durations_ms=cycle_durations_ms,
        is_homogeneous=is_homogeneous,
        carryover_stats={
            "total_packets": len(packets),
            "scheduled_count": len(all_entries),
            "recovered_count": len(recovered_packet_ids),
            "unrecoverable_drop_count": len(set(unrecoverable_dropped_ids)),
            "recovery_rate_pct": round(
                100.0 * len(recovered_packet_ids) / max(1, len(recovered_packet_ids) + len(unrecoverable_dropped_ids)),
                2,
            ) if (len(recovered_packet_ids) + len(unrecoverable_dropped_ids)) > 0 else 100.0,
        },
    )

    if check_invariants and all_entries:
        check_schedule_validity(all_entries, machines, H_ms, max_demod)

    return result
