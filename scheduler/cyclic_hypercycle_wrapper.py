"""Cyclic Executive Wrapper with Inter-Cycle Carryover Buffer.

Implements a hierarchical multi-cycle executive for periodic LoRaWAN traffic:
  - Major Hypercycle: H (e.g. 100s) = lcm(T_k), the master macro-horizon.
  - Minor Cycles: tau (e.g. 10s), the operational dispatch frames (H = K * tau).
  - Carryover Buffer: Packets dropped in minor cycle k due to transient capacity
    or demodulation congestion are deferred to cycle k+1 if their remaining
    slack allows (D_i >= (k+1)*tau + min_j P_ij).
  - Carryover packets keep their original priority and absolute deadline.

In every minor cycle k, load <= 2 * w_k* <= 2 * OPT_k, where OPT_k covers the packets
of the last Phase 1 run in that cycle. Load <= tau_k is enforced by the scheduler's
drop check; it does not follow from the bound.
"""


from config_loader import SimConfig
from data_structures import (
    INF,
    CyclicScheduleResult,
    Machine,
    Packet,
    ScheduleEntry,
    ScheduleResult,
)
from scheduler.lorawan_scheduler import lorawan_hypercycle_scheduler
from validator.invariant_checker import check_schedule_validity


def _admission_witness(
    candidate_packets: list[Packet],
    machines: list[Machine],
    P_full: list[list[int]],
    tau_k: int,
    max_demod: int,
    E_full: list[list[float]] | None = None,
) -> tuple[ScheduleResult | None, float]:
    """Construct a frame schedule with machine load <= twice a proven lower bound."""
    m = len(machines)
    if not candidate_packets:
        return ScheduleResult(feasible=True), 0.0
    if not m or max_demod <= 0 or tau_k <= 0:
        return None, float("inf")

    minima = [min(P_full[p.id]) for p in candidate_packets]
    if max(minima) >= INF:
        return None, float("inf")
    lower = max(*minima, (sum(minima) + m - 1) // m)
    loads = [0] * m
    machine_free = [0] * m
    receiver_free = [0] * min(m, max_demod)
    result = ScheduleResult(feasible=True, approx_ratio_w=lower)
    ratio = 0.0
    for pkt in sorted(candidate_packets, key=lambda p: (p.deadline, -p.priority, p.id)):
        lane = min(range(len(receiver_free)), key=receiver_free.__getitem__)
        options = []
        limit = min(tau_k, pkt.deadline)
        for j, duration in enumerate(P_full[pkt.id]):
            if duration >= INF or duration > lower or loads[j] + duration > 2 * lower:
                continue
            start = max(pkt.release_time, machine_free[j], receiver_free[lane])
            finish = start + duration
            if finish <= limit:
                energy = E_full[pkt.id][j] if E_full is not None else 0
                options.append((energy, finish, loads[j], j, start))
        if not options:
            return None, float("inf")
        _, finish, _, j, start = min(options)
        loads[j] += finish - start
        machine_free[j] = receiver_free[lane] = finish
        ratio = max(ratio, finish / limit)
        result.entries.append(
            ScheduleEntry(
                pkt.id,
                j,
                start,
                finish,
                pkt.deadline,
                deadline_met=True,
                sf=machines[j].sf,
                channel=machines[j].channel,
                release_time=pkt.release_time,
            ),
        )
    result.makespan_ms = max(machine_free)
    result.machine_makespan_ms = max(loads)
    result.phase1_packet_ids = [p.id for p in candidate_packets]
    return result, ratio


def check_apr_feasibility(
    candidate_packets: list[Packet], machines: list[Machine], P_full: list[list[int]],
    tau_k: int, max_demod: int = 8,
) -> tuple[bool, float]:
    """Return witness success and maximum finish/deadline ratio, or infinity."""
    witness, ratio = _admission_witness(
        candidate_packets, machines, P_full, tau_k, max_demod,
    )
    return witness is not None, ratio


def run_cyclic_hypercycle_scheduler(
    packets: list[Packet],
    machines: list[Machine],
    P_full: list[list[int]],
    config: SimConfig,
    E_full: list[list[float]] | None = None,
    check_invariants: bool = False,
    enable_energy_opt: bool = True,
) -> CyclicScheduleResult:
    """Execute the Cyclic Executive scheduling framework over hypercycle [0, H).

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
    hypercycle_ms = config.network.hypercycle_duration_ms
    cyclic_cfg = config.cyclic_executive

    # Determine minor cycle durations: supports both homogeneous (uniform) and heterogeneous (variable-length) frames
    if cyclic_cfg.minor_cycle_durations_ms:
        cycle_durations_ms = [int(d) for d in cyclic_cfg.minor_cycle_durations_ms]
        if any(d <= 0 for d in cycle_durations_ms):
            msg = f"All minor cycle durations must be positive: {cycle_durations_ms}"
            raise ValueError(msg)
        if sum(cycle_durations_ms) != hypercycle_ms:
            msg = (
                f"Sum of heterogeneous minor cycle durations ({sum(cycle_durations_ms)} ms) "
                f"must equal hypercycle duration H={hypercycle_ms} ms."
            )
            raise ValueError(
                msg,
            )
        is_homogeneous = len(set(cycle_durations_ms)) == 1
    else:
        tau_ms = cyclic_cfg.minor_cycle_duration_ms
        if tau_ms <= 0:
            msg = f"Minor cycle duration tau_ms={tau_ms} must be positive."
            raise ValueError(msg)
        if hypercycle_ms % tau_ms != 0:
            msg = (
                f"Hypercycle duration H={hypercycle_ms} ms must be an integer multiple of "
                f"minor cycle duration tau={tau_ms} ms (H % tau = {hypercycle_ms % tau_ms})."
            )
            raise ValueError(
                msg,
            )
        cycle_durations_ms = [tau_ms] * (hypercycle_ms // tau_ms)
        is_homogeneous = True

    num_cycles = len(cycle_durations_ms)

    # Compute execution window [t_start, t_end) for each minor cycle
    cycle_windows: list[tuple[int, int]] = []
    cur_t = 0
    for dur in cycle_durations_ms:
        cycle_windows.append((cur_t, cur_t + dur))
        cur_t += dur

    max_demod = config.gateway.max_concurrent_demodulations
    enable_carryover = cyclic_cfg.enable_packet_carryover
    max_hops = cyclic_cfg.max_carryover_cycles

    pkt_by_id: dict[int, Packet] = {pkt.id: pkt for pkt in packets}
    m = len(machines)

    # Precompute minimum feasible ToA for each packet across all machines
    min_toa_by_id: dict[int, int] = {}
    for pkt in packets:
        feasible_toas = [P_full[pkt.id][j] for j in range(m) if P_full[pkt.id][j] < INF]
        min_toa_by_id[pkt.id] = min(feasible_toas) if feasible_toas else INF

    # Partition newly arriving packets into minor cycles by release time window
    cycle_arrivals: list[list[Packet]] = [[] for _ in range(num_cycles)]
    for pkt in packets:
        rel = pkt.release_time
        placed_cycle = -1
        for k, (w_start, w_end) in enumerate(cycle_windows):
            if w_start <= rel < w_end:
                placed_cycle = k
                break
        if placed_cycle == -1:
            placed_cycle = num_cycles - 1 if rel >= hypercycle_ms else 0
        cycle_arrivals[placed_cycle].append(pkt)

    # Carryover buffer: map packet_id -> current_hops
    carryover_buffer: dict[int, int] = {}

    all_entries: list[ScheduleEntry] = []
    recovered_packet_ids: list[int] = []
    unrecoverable_dropped_ids: list[int] = []
    cycle_results: list[dict] = []

    # Iterate through minor cycles (uniform or variable-length)
    for k, (t_start, t_end) in enumerate(cycle_windows):
        tau_k = t_end - t_start

        # 1. Prune carryover buffer: check for expired deadlines or hop limits
        eligible_carryover_pids: list[int] = []
        for pid, _hops in list(carryover_buffer.items()):
            p = pkt_by_id[pid]
            earliest_completion = t_start + min_toa_by_id[pid]

            if earliest_completion > p.deadline:
                # Unrecoverable deadline miss
                unrecoverable_dropped_ids.append(pid)
                del carryover_buffer[pid]
            else:
                eligible_carryover_pids.append(pid)

        # 2. Assemble candidate set for cycle k (set of message = pending + arrivals)
        messages: list[Packet] = []

        # (a) New arrivals
        for p in cycle_arrivals[k]:
            local_rel = max(0, p.release_time - t_start)
            local_dead = min(tau_k, p.deadline - t_start)
            messages.append(
                Packet(
                    id=p.id,
                    release_time=local_rel,
                    deadline=local_dead,
                    priority=p.priority,
                    payload_size=p.payload_size,
                    device_id=p.device_id,
                    period=p.period,
                ),
            )

        # (b) Eligible carryover packets (NO priority enhancement for next hop packet)
        for pid in eligible_carryover_pids:
            p = pkt_by_id[pid]
            # No priority escalation: carryover packet keeps original priority
            local_dead = min(tau_k, p.deadline - t_start)
            messages.append(
                Packet(
                    id=p.id,
                    release_time=0,  # Available immediately at cycle start
                    deadline=local_dead,
                    priority=p.priority,  # Original priority, no boost
                    payload_size=p.payload_size,
                    device_id=p.device_id,
                    period=p.period,
                ),
            )

        if not messages:
            cycle_results.append(
                {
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
                },
            )
            continue

        # Sort messages by deadline (earliest deadline first)
        messages.sort(key=lambda p: (p.deadline, -p.priority, p.id))

        # 3. Process each message using APR ratio check and packing algorithm fallback
        done: list[Packet] = []
        last_feasible_schedule: ScheduleResult | None = None
        apr_shortcircuits = 0
        packing_runs = 0
        cycle_drops = 0

        for msg in messages:
            candidate_set = [*done, msg]

            # Use APR ratio to determine if it is feasible to schedule
            witness, _ = _admission_witness(
                candidate_set,
                machines,
                P_full,
                tau_k,
                max_demod,
                E_full if enable_energy_opt else None,
            )

            if witness is not None:
                last_feasible_schedule = witness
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
            if (
                len(test_res.entries) == len(candidate_set)
                and len(test_res.dropped_packet_ids) == 0
            ):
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
                    if (
                        (earliest_next_finish <= orig_p.deadline)
                        and (current_hops + 1 <= max_hops)
                        and (next_t_start < hypercycle_ms)
                    ):
                        carryover_buffer[msg.id] = current_hops + 1
                    else:
                        unrecoverable_dropped_ids.append(msg.id)
                        if msg.id in carryover_buffer:
                            del carryover_buffer[msg.id]

        # 4. Finalize schedule for the done set in cycle k
        local_res = last_feasible_schedule or ScheduleResult()

        # 5. Map scheduled entries back to global timeline [t_start, t_end)
        scheduled_in_cycle: set[int] = set()
        recovered_in_cycle = 0

        for entry in local_res.entries:
            global_start = entry.start_time + t_start
            global_finish = entry.finish_time + t_start
            orig_p = pkt_by_id[entry.packet_id]
            is_met = global_finish <= orig_p.deadline

            all_entries.append(
                ScheduleEntry(
                    packet_id=entry.packet_id,
                    machine_id=entry.machine_id,
                    start_time=global_start,
                    finish_time=global_finish,
                    deadline=orig_p.deadline,
                    deadline_met=is_met,
                    sf=entry.sf,
                    channel=entry.channel,
                    release_time=orig_p.release_time,
                ),
            )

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

        cycle_results.append(
            {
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
            },
        )

    # Flush any remaining unserviced packets in carryover buffer at hypercycle end
    unrecoverable_dropped_ids.extend(carryover_buffer)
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

    machine_loads = [0] * m
    for entry in all_entries:
        machine_loads[entry.machine_id] += entry.finish_time - entry.start_time

    # Construct final CyclicScheduleResult
    result = CyclicScheduleResult(
        entries=all_entries,
        dropped_packet_ids=list(set(unrecoverable_dropped_ids)),
        makespan_ms=global_makespan_ms,
        machine_makespan_ms=max(machine_loads, default=0),
        peak_frame_machine_load_ms=max(
            (c["machine_makespan_ms"] for c in cycle_results), default=0,
        ),
        approx_ratio_w=max((c["w_star_ms"] for c in cycle_results), default=0),
        feasible=not unrecoverable_dropped_ids,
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
                100.0
                * len(recovered_packet_ids)
                / max(1, len(recovered_packet_ids) + len(unrecoverable_dropped_ids)),
                2,
            )
            if (len(recovered_packet_ids) + len(unrecoverable_dropped_ids)) > 0
            else 100.0,
        },
    )

    if check_invariants:
        check_schedule_validity(
            all_entries, machines, hypercycle_ms, max_demod, packets=packets,
            P_full=P_full, dropped_packet_ids=result.dropped_packet_ids,
        )

    return result
