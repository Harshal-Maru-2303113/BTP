"""LoRaWAN-Hypercycle-Scheduler  (Algorithm 3).

End-to-end scheduling framework that integrates:
  Phase 1 - Unrelated machine makespan minimisation (2-approximation)
  Phase 2 - Per-channel EDF timeline with demod-aware placement
  Phase 3 - Priority-based packet dropping (deadline + demod violations)

The demod limit is checked DURING Phase 2 (segment tree) rather than as a
post-hoc check, so violations are caught at placement time and packets are
time-shifted or moved to another machine before resorting to drops.
"""

import heapq

from approximation.binary_search import find_2approx_assignment
from approximation.graph_utils import compute_loads
from data_structures import (
    INF,
    Machine,
    Packet,
    ScheduleEntry,
    ScheduleResult,
)
from lorawan_toa import compute_cost_matrix
from scheduler.energy_optimizer import energy_optimal_downshift
from segment_tree import SegmentTree
from validator.invariant_checker import (
    InvariantError,
    check_assignment_feasibility,
    check_schedule_validity,
)


def _earliest_free_start(
    demod_tree: SegmentTree,
    start: int,
    latest_finish: int,
    toa: int,
    max_demod: int,
) -> int | None:
    """Earliest s >= start with s + toa <= latest_finish and a free demod path."""
    s = start
    while s + toa <= latest_finish:
        last_full = demod_tree.last_at_least(s, s + toa - 1, max_demod)
        if last_full < 0:
            return s
        s = last_full + 1  # any window containing last_full is also full
    return None


def _build_edf_timeline_with_demod(
    pkt_map: dict[int, Packet],
    machines: list[Machine],
    P: list[list[int]],
    alpha: list[int],
    H_ms: int,
    max_demod: int,
    candidate_ids: list[int],
    w_star: int,
) -> tuple[list[ScheduleEntry], list[tuple[int, set[int]]]]:
    """Phase 2: build per-machine timelines under the gateway demodulation limit.

    Each machine runs non-preemptive EDF: among packets already released, the
    earliest deadline goes next; if none is released, the earliest release does.
    A packet that cannot finish in time on its machine moves to the machine with
    the earliest feasible finish, keeping P <= w* and load <= min(2w*, H), so the
    Phase 1 bound survives. alpha is updated in place for such moves.

    shortcut: never idles a machine for a later urgent packet, so a long packet
    can still block one; upgrade to idle-time insertion if such drops matter.

    Each violator records the IDs of earlier reservations blocking its window.
    """
    n = len(candidate_ids)
    m = len(machines)
    release = [pkt_map[pid].release_time for pid in candidate_ids]
    deadline = [min(pkt_map[pid].deadline, H_ms) for pid in candidate_ids]

    pending: list[list[int]] = [[] for _ in range(m)]
    for li in range(n):
        pending[alpha[li]].append(li)

    loads = compute_loads(n, m, P, alpha)
    load_cap = min(2 * w_star, H_ms)
    demod_tree = SegmentTree(H_ms)
    cursor = [0] * m
    heap: list[tuple[int, int, int]] = []  # (tentative_start, local_idx, machine)

    def push_next(j: int, earliest: int = 0) -> None:
        jobs = pending[j]
        if not jobs:
            return
        earliest = max(earliest, cursor[j])
        released = [li for li in jobs if release[li] <= earliest]
        if released:
            li = min(released, key=lambda x: (deadline[x], x))
        else:
            li = min(jobs, key=lambda x: (release[x], deadline[x], x))
        jobs.remove(li)
        heapq.heappush(heap, (max(earliest, release[li]), li, j))

    for j in range(m):
        push_next(j)

    entries: list[ScheduleEntry] = []
    violators: list[tuple[int, set[int]]] = []

    def start_on(job: int, machine: int, limit: int) -> int | None:
        return _earliest_free_start(
            demod_tree,
            max(cursor[machine], release[job]),
            limit,
            P[job][machine],
            max_demod,
        )

    while heap:
        now, li, j = heapq.heappop(heap)
        latest_finish = min(deadline[li], H_ms)
        # Another machine may have relocated a packet here since this event was queued.
        if cursor[j] > now:
            pending[j].append(li)
            push_next(j)
            continue
        target = j
        s = _earliest_free_start(demod_tree, now, latest_finish, P[li][j], max_demod)
        if s is not None and s > now:
            # Let other machines dispatch first and redo EDF when this receiver
            # opens, or when a more urgent job becomes ready in an earlier gap.
            wake = min(
                (release[k] for k in pending[j]
                 if now < release[k] < s and (deadline[k], k) < (deadline[li], li)),
                default=s,
            )
            pending[j].append(li)
            push_next(j, wake)
            continue
        if s is None:
            # Deadline-aware repair: any machine that respects the Phase 1 bound.
            options = []
            for k in range(m):
                if k != j and P[li][k] <= w_star and loads[k] + P[li][k] <= load_cap:
                    start = start_on(li, k, latest_finish)
                    if start is not None:
                        options.append((start + P[li][k], k, start))
            if options:
                _, target, s = min(options)
                loads[j] -= P[li][j]
                loads[target] += P[li][target]
                alpha[li] = target

        if s is None:
            blockers = set()
            window = latest_finish - release[li]
            for entry in entries:
                left = max(entry.start_time, release[li])
                right = min(entry.finish_time, latest_finish) - 1
                if left > right:
                    continue
                on_eligible_machine = P[li][entry.machine_id] <= min(window, w_star)
                if on_eligible_machine or demod_tree.range_max(left, right) >= max_demod:
                    blockers.add(entry.packet_id)
            violators.append((li, blockers))
        else:
            f = s + P[li][target]
            demod_tree.range_add(s, f - 1, 1)
            cursor[target] = f
            mach = machines[target]
            entries.append(
                ScheduleEntry(
                    packet_id=candidate_ids[li],
                    machine_id=target,
                    start_time=s,
                    finish_time=f,
                    deadline=pkt_map[candidate_ids[li]].deadline,
                    deadline_met=True,
                    sf=mach.sf,
                    channel=mach.channel,
                    release_time=release[li],
                ),
            )

        push_next(j)

    return entries, violators


def _pick_drop_victim(
    violators: list[tuple[int, set[int]]],
    candidate_ids: list[int],
    pkt_map: dict[int, Packet],
    H_ms: int,
) -> int:
    """Drop by priority among packets that missed and their actual blockers."""
    pool = set()
    for li, blockers in violators:
        pool.add(candidate_ids[li])
        pool.update(blockers)
    return min(
        pool,
        key=lambda pid: (pkt_map[pid].priority, -min(pkt_map[pid].deadline, H_ms), pid),
    )


def lorawan_hypercycle_scheduler(
    packets: list[Packet],
    machines: list[Machine],
    P_full: list[list[int]],
    H_ms: int,
    max_demod: int,
    check_invariants: bool = False,
    E_full: list[list[float]] | None = None,
    enable_energy_opt: bool = True,
) -> ScheduleResult:
    """Schedule a LoRaWAN hypercycle with energy minimization (Algorithms 3 and 4).

    Complete end-to-end scheduling pipeline:
      1. Clamp deadlines to H. Drop packets with no usable machine.
      2. Loop:
         a. Phase 1: 2-approx makespan minimisation (Gairing et al. 2007).
         b. If makespan > H → drop lowest-priority, restart Phase 1.
         c. Phase 1.5: Energy-optimal capacity-constrained downshifting.
            Reduces energy while keeping max load <= 2 * w*.
         d. Phase 2: EDF timeline with demod-aware placement and repair.
         e. Phase 3: Priority-based drop of a violator or its blocker, retry Phase 2.
         f. If clean → return schedule.

    The final load satisfies load <= 2 * w* <= 2 * OPT(result.phase1_packet_ids).
    It need not hold against OPT of the scheduled subset, because dropping
    packets can lower OPT below w*.
    """
    m = len(machines)
    result = ScheduleResult()


    pkt_by_id = {pkt.id: pkt for pkt in packets}
    candidate_ids: list[int] = []
    for pkt in packets:
        if any(
            toa < INF and max(0, pkt.release_time) + toa <= min(pkt.deadline, H_ms)
            for toa in P_full[pkt.id]
        ):
            candidate_ids.append(pkt.id)
        else:
            result.add_drop(pkt.id)

    b = 1.0 + 1.0 / m if m > 0 else 2.0

    while candidate_ids:
        n_cand = len(candidate_ids)

        # Local matrices: local_idx → candidate_ids[local_idx]
        local_toas = [list(P_full[pid]) for pid in candidate_ids]
        local_energy = None
        if E_full is not None:
            local_energy = [list(E_full[pid]) for pid in candidate_ids]

        # ---- Phase 1: Makespan Minimisation ---- #
        local_costs = compute_cost_matrix(local_toas, m)

        alpha, w_star = find_2approx_assignment(
            n_cand,
            m,
            local_toas,
            local_costs,
            b,
            H_ms=H_ms,
            check_invariants=check_invariants,
        )

        # No assignment within H, or makespan above H: drop one and restart Phase 1.
        makespan = (
            max(compute_loads(n_cand, m, local_toas, alpha)) if alpha is not None else 0
        )
        if alpha is None or makespan > H_ms:
            victim_id = min(
                candidate_ids,
                key=lambda pid: (
                    pkt_by_id[pid].priority,
                    -min(pkt_by_id[pid].deadline, H_ms),
                    pid,
                ),
            )
            result.add_drop(victim_id)
            candidate_ids.remove(victim_id)
            continue

        result.approx_ratio_w = w_star
        result.phase1_packet_ids = list(candidate_ids)

        # ---- Phase 1.5: Energy-Optimal Capacity-Constrained Downshift ---- #
        if local_energy is not None and enable_energy_opt:
            alpha, energy_stats = energy_optimal_downshift(
                n=n_cand,
                m=m,
                P=local_toas,
                E=local_energy,
                alpha=alpha,
                w_star=w_star,
                machines=machines,
                H_ms=H_ms,
            )
            result.energy_stats = energy_stats

        if check_invariants:
            check_assignment_feasibility(n_cand, m, local_toas, alpha, w_star)

        # ---- Phase 2 + 3: EDF timeline with demod check ---- #
        # Retry Phase 2 after dropping offenders without re-running Phase 1
        while candidate_ids:
            entries, violators = _build_edf_timeline_with_demod(
                pkt_by_id,
                machines,
                local_toas,
                alpha,
                H_ms,
                max_demod,
                candidate_ids,
                w_star,
            )

            if not violators:
                # ---- All clear: build final result ---- #
                result.entries = entries
                result.makespan_ms = max(
                    (e.finish_time for e in entries),
                    default=0,
                )
                final_loads = compute_loads(len(candidate_ids), m, local_toas, alpha)
                result.machine_makespan_ms = max(final_loads, default=0)
                result.feasible = not result.dropped_packet_ids

                if check_invariants:
                    if result.machine_makespan_ms > 2 * w_star:
                        msg = f"Load {result.machine_makespan_ms} > 2w* = {2 * w_star}"
                        raise InvariantError(msg)
                    check_schedule_validity(
                        entries, machines, H_ms, max_demod, packets=packets,
                        P_full=P_full, dropped_packet_ids=result.dropped_packet_ids,
                    )

                if local_energy is not None:
                    final_e_mj = sum(
                        local_energy[li][alpha[li]]
                        for li in range(len(candidate_ids))
                        if local_energy[li][alpha[li]] < INF
                    )
                    result.energy_stats["scheduled_energy_mj"] = round(final_e_mj, 3)

                return result

            # ---- Drop a violator or a lower-priority blocker ---- #
            victim_id = _pick_drop_victim(
                violators,
                candidate_ids,
                pkt_by_id,
                H_ms,
            )
            result.add_drop(victim_id)

            victim_idx = candidate_ids.index(victim_id)
            candidate_ids.pop(victim_idx)
            alpha.pop(victim_idx)
            local_toas.pop(victim_idx)
            if local_energy is not None:
                local_energy.pop(victim_idx)

        # If all candidates dropped
        break

    result.feasible = not result.dropped_packet_ids
    if check_invariants:
        check_schedule_validity(
            result.entries, machines, H_ms, max_demod, packets=packets,
            P_full=P_full, dropped_packet_ids=result.dropped_packet_ids,
        )
    return result
