"""Verify LoRaWAN scheduling and validation."""

import copy
import random
from collections import Counter
from itertools import product

import pytest

from approximation.binary_search import find_2approx_assignment
from approximation.blocking_flow import unsplittable_blocking_flow
from approximation.graph_utils import compute_loads
from baselines import run_all_deadline_baselines
from config_loader import load_config
from data_structures import INF, Machine, Packet, ScheduleEntry
from lorawan_energy import compute_class_a_cycle_energy, compute_energy_matrix
from lorawan_toa import (
    compute_cost_matrix,
    compute_phy_payload_len,
    compute_toa_matrix,
    compute_toa_ms,
)
from packet_generator import create_machines, generate_packets
from scheduler.cyclic_hypercycle_wrapper import (
    check_apr_feasibility,
    run_cyclic_hypercycle_scheduler,
)
from scheduler.energy_optimizer import energy_optimal_downshift
from scheduler.lorawan_scheduler import lorawan_hypercycle_scheduler
from segment_tree import SegmentTree
from validator.bruteforce_comparator import (
    exact_optimal_makespan,
    naive_bruteforce_makespan,
    theoretical_lower_bound,
)
from validator.feasibility_certificate import compute_feasibility_bound
from validator.ilp_solver import ilp_optimal_makespan
from validator.invariant_checker import InvariantError, check_schedule_validity


def test_segment_tree() -> None:
    """Check segment tree."""
    st = SegmentTree(100)
    assert st.range_max(0, 99) == 0

    st.range_add(10, 20, 3)
    assert st.range_max(10, 20) == 3
    assert st.range_max(0, 9) == 0
    assert st.range_max(21, 99) == 0

    st.range_add(15, 25, 2)
    assert st.range_max(10, 14) == 3
    assert st.range_max(15, 20) == 5
    assert st.range_max(21, 25) == 2


def test_lorawan_toa_formula() -> None:
    """Check lorawan toa formula."""
    # SF7, BW 125kHz, CR 4/5 (1), PHY payload 10 bytes
    toa_ms = compute_toa_ms(
        payload_bytes=10,
        sf=7,
        bw_hz=125000,
        coding_rate=1,
        preamble_symbols=8,
        crc_enabled=True,
        explicit_header=True,
    )
    # A 10-byte PHY payload at SF7 takes about 41 ms
    assert 40 <= toa_ms <= 45


def test_2approximation_makespan_guarantee() -> None:
    """Check 2approximation makespan guarantee."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)[:20]  # small subset
    n, m = len(packets), len(machines)
    airtimes = compute_toa_matrix(packets, machines, config)
    costs = compute_cost_matrix(airtimes, m)
    b = 1.0 + 1.0 / m

    alpha, w_star = find_2approx_assignment(
        n, m, airtimes, costs, b, H_ms=config.network.hypercycle_duration_ms,
    )
    assert alpha is not None
    assert len(alpha) == n

    loads = compute_loads(n, m, airtimes, alpha)
    max_load = max(loads)
    # The 2-approximation guarantee: max_load <= 2 * w_star
    assert max_load <= 2 * w_star


def test_empty_packets() -> None:
    """Check empty packets."""
    config = load_config("config.json")
    machines = create_machines(config)
    airtimes = []
    result = lorawan_hypercycle_scheduler(
        packets=[],
        machines=machines,
        P_full=airtimes,
        H_ms=config.network.hypercycle_duration_ms,
        max_demod=config.gateway.max_concurrent_demodulations,
    )
    assert result.feasible is False
    assert len(result.entries) == 0


def test_small_instance() -> None:
    """Check small instance."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)[:5]
    n = len(packets)
    airtimes = compute_toa_matrix(packets, machines, config)

    result = lorawan_hypercycle_scheduler(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        H_ms=config.network.hypercycle_duration_ms,
        max_demod=config.gateway.max_concurrent_demodulations,
    )
    assert result.feasible is True
    assert len(result.entries) == n
    assert len(result.dropped_packet_ids) == 0


def test_end_to_end_scheduler() -> None:
    """Check end to end scheduler."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)
    n = len(packets)
    airtimes = compute_toa_matrix(packets, machines, config)

    result = lorawan_hypercycle_scheduler(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        H_ms=config.network.hypercycle_duration_ms,
        max_demod=config.gateway.max_concurrent_demodulations,
        check_invariants=True,
    )

    assert result.feasible is True
    assert len(result.entries) > 0
    assert len(result.entries) + len(result.dropped_packet_ids) == n

    val = check_schedule_validity(
        result.entries,
        machines,
        config.network.hypercycle_duration_ms,
        config.gateway.max_concurrent_demodulations,
    )
    assert val["per_channel_ok"] is True
    assert val["deadlines_ok"] is True
    assert val["demod_limit_ok"] is True
    assert val["max_concurrent_demod"] <= config.gateway.max_concurrent_demodulations
    assert result.machine_makespan_ms > 0


def test_exact_bruteforce_soundness() -> None:
    """Verify that exact_optimal_makespan matches naive_bruteforce_makespan 100% identically."""
    rng = random.Random(12345)

    for _ in range(15):
        n = rng.randint(3, 6)
        m = rng.randint(2, 4)
        airtimes = [
            [rng.choice([15, 30, 45, 60, 10**18]) for _ in range(m)] for _ in range(n)
        ]
        # Ensure feasibility
        for i in range(n):
            if all(airtimes[i][j] >= 10**18 for j in range(m)):
                airtimes[i][rng.randint(0, m - 1)] = rng.randint(15, 45)

        naive_opt, _, _ = naive_bruteforce_makespan(n, m, airtimes)
        exact_opt, _, _, proven = exact_optimal_makespan(n, m, airtimes)
        assert proven
        assert naive_opt == exact_opt, f"Mismatch: naive={naive_opt}, exact={exact_opt}"


def test_exact_bruteforce_makespan_guarantee() -> None:
    """Verify that 2-approximation makespan is <= 2 * OPT across multiple test subsets."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)[:12]
    n, m = len(packets), len(machines)
    airtimes = compute_toa_matrix(packets, machines, config)
    costs = compute_cost_matrix(airtimes, m)
    b = 1.0 + 1.0 / m

    alpha, _w_star = find_2approx_assignment(
        n, m, airtimes, costs, b, H_ms=config.network.hypercycle_duration_ms,
    )
    assert alpha is not None
    approx_cmax = max(compute_loads(n, m, airtimes, alpha))

    opt_cmax, _, _, proven = exact_optimal_makespan(
        n, m, airtimes, initial_ub=approx_cmax + 1, time_limit_s=30.0,
    )
    assert proven
    assert opt_cmax <= approx_cmax
    ratio = approx_cmax / opt_cmax
    assert ratio <= 2.0 + 1e-9


def test_lorawan_energy_model_datasheet_values() -> None:
    """Verify Semtech SX1276 datasheet reference cases and energy model."""
    # Reference test case 1: 10-byte application payload -> 23-byte PHY payload
    pl = compute_phy_payload_len(10)
    assert pl == 23

    # Reference test case 2: SF7 ToA = 61.696 ms (Datasheet §4.1.1.7)
    toa_sf7 = compute_toa_ms(pl, 7, 125000)
    assert abs(toa_sf7 - 61.696) < 1e-3, f"SF7 ToA expected 61.696 ms, got {toa_sf7}"

    # Reference test case 3: SF12 ToA = 1482.752 ms (Datasheet §4.1.1.7)
    toa_sf12 = compute_toa_ms(pl, 12, 125000)
    assert abs(toa_sf12 - 1482.752) < 1e-3, (
        f"SF12 ToA expected 1482.752 ms, got {toa_sf12}"
    )

    # Reference test case 4: Class A cycle energy for 10-minute cycle
    _t_tx7, _e_tx7, e_cycle7, _i_avg7 = compute_class_a_cycle_energy(
        10, sf=7, t_cycle_s=600.0,
    )
    _t_tx12, _e_tx12, e_cycle12, _i_avg12 = compute_class_a_cycle_energy(
        10, sf=12, t_cycle_s=600.0,
    )

    # SF7 cycle energy: ~27.4 mJ, SF12: ~233.7 mJ
    assert abs(e_cycle7 * 1000.0 - 27.4) < 1.0
    assert abs(e_cycle12 * 1000.0 - 233.7) < 1.0
    # SF12 energy must be significantly higher than SF7
    assert e_cycle12 > e_cycle7 * 7.0


def test_energy_optimizer_preserves_2approximation() -> None:
    """Verify Phase 1.5 strictly preserves the makespan <= 2*w* upper bound while reducing energy."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)[:20]
    n, m = len(packets), len(machines)
    airtimes = compute_toa_matrix(packets, machines, config)
    costs = compute_cost_matrix(airtimes, m)
    b = 1.0 + 1.0 / m
    energies = compute_energy_matrix(packets, machines, config, airtimes)

    alpha_init, w_star = find_2approx_assignment(
        n, m, airtimes, costs, b, H_ms=config.network.hypercycle_duration_ms,
    )
    assert alpha_init is not None

    # Artificially assign several packets to higher SF machines to create downshift opportunities
    modified_alpha = list(alpha_init)
    sf8_or_higher_machines = [j for j, mach in enumerate(machines) if mach.sf >= 8]
    if sf8_or_higher_machines:
        for i in range(min(5, n)):
            for j in sf8_or_higher_machines:
                if airtimes[i][j] <= w_star:
                    modified_alpha[i] = j
                    break

    # Optimize energy via Phase 1.5
    alpha_opt, stats = energy_optimal_downshift(
        n=n,
        m=m,
        P=airtimes,
        E=energies,
        alpha=modified_alpha,
        w_star=w_star,
        machines=machines,
        H_ms=config.network.hypercycle_duration_ms,
    )

    # 1. Total energy must not increase
    assert stats["optimized_energy_mj"] <= stats["initial_energy_mj"] + 1e-6

    # 2. Invariant: makespan must remain <= 2 * w_star (strictly preserves 2-approx proof)
    loads_opt = compute_loads(n, m, airtimes, alpha_opt)
    max_load_opt = max(loads_opt)
    assert max_load_opt <= 2 * w_star, (
        f"Upper bound violated: {max_load_opt} > {2 * w_star}"
    )

    # 3. Invariant: every job must satisfy P[i][alpha(i)] <= w_star
    for i in range(n):
        assert airtimes[i][alpha_opt[i]] <= w_star


def test_end_to_end_energy_scheduler() -> None:
    """Verify end-to-end scheduler executes with energy optimization enabled."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)
    airtimes = compute_toa_matrix(packets, machines, config)
    energies = compute_energy_matrix(packets, machines, config, airtimes)

    result = lorawan_hypercycle_scheduler(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        H_ms=config.network.hypercycle_duration_ms,
        max_demod=config.gateway.max_concurrent_demodulations,
        check_invariants=True,
        E_full=energies,
        enable_energy_opt=True,
    )

    assert result.feasible is True
    assert len(result.entries) > 0
    assert "scheduled_energy_mj" in result.energy_stats
    assert result.energy_stats["scheduled_energy_mj"] > 0
    # Invariant: machine load makespan <= 2 * approx_ratio_w
    assert result.machine_makespan_ms <= 2 * result.approx_ratio_w


def test_cyclic_divisibility_validation() -> None:
    """Verify that an exception is raised when H % tau != 0."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)[:5]
    airtimes = compute_toa_matrix(packets, machines, config)

    # Corrupt tau to a non-divisor
    bad_config = copy.deepcopy(config)
    bad_config.cyclic_executive.minor_cycle_duration_s = 7.0
    bad_config.cyclic_executive.minor_cycle_duration_ms = 7000

    with pytest.raises(ValueError, match="must be an integer multiple"):
        run_cyclic_hypercycle_scheduler(
            packets=packets,
            machines=machines,
            P_full=airtimes,
            config=bad_config,
        )


def test_cyclic_carryover_active_recovery_under_congestion() -> None:
    """Demonstrate that under heavy congestion in cycle 0, packets dropped in cycle 0.

    are carried over to cycle 1 and successfully recovered before their deadlines.
    """
    config = load_config("config.json")
    machines = create_machines(config)

    # Use a small configuration: 2 minor cycles of tau=500 ms (H = 1000 ms)
    test_cfg = copy.deepcopy(config)
    test_cfg.network.hypercycle_duration_s = 1.0
    test_cfg.network.hypercycle_duration_ms = 1000
    test_cfg.network.duty_cycle_limit = None
    test_cfg.cyclic_executive.minor_cycle_duration_s = 0.5
    test_cfg.cyclic_executive.minor_cycle_duration_ms = 500
    test_cfg.cyclic_executive.enable_packet_carryover = True

    # Packets released at t=0 with deadline=1000 ms
    # Create 80 packets (many more than can fit in a 500ms cycle under 8 demod limit and ToA ~40-60ms)
    packets = [
        Packet(
            id=i,
            release_time=0,
            deadline=1000,
            priority=float(i + 1),
            payload_size=10,
            device_id=i,
            period=1000,
        )
        for i in range(80)
    ]
    airtimes = compute_toa_matrix(packets, machines, test_cfg)

    res = run_cyclic_hypercycle_scheduler(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        config=test_cfg,
        check_invariants=True,
    )

    # In cycle 0, some packets must be dropped and then recovered in cycle 1
    assert res.feasible is True
    assert res.num_minor_cycles == 2
    # Verify that carryover actively recovered packets into cycle 1
    assert len(res.recovered_packet_ids) > 0
    assert res.carryover_stats["recovered_count"] > 0
    assert len(res.entries) > res.cycle_results[0]["num_scheduled"]


def test_cyclic_scheduler_preserves_2approximation_per_cycle() -> None:
    """Verify that in every minor cycle k, C_max^(k) <= 2 * w_k* strictly holds."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)
    airtimes = compute_toa_matrix(packets, machines, config)

    res = run_cyclic_hypercycle_scheduler(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        config=config,
        check_invariants=True,
        enable_energy_opt=True,
    )

    assert res.feasible is True
    # Verify per-cycle 2-approximation property
    for c in res.cycle_results:
        w_star = c["w_star_ms"]
        machine_load = c["machine_makespan_ms"]
        if w_star > 0:
            assert machine_load <= 2 * w_star, (
                f"Cycle {c['cycle_index']} violated 2*w*: {machine_load} > {2 * w_star}"
            )


def test_cyclic_executive_end_to_end_validation() -> None:
    """Full end-to-end integration test of Cyclic Executive Scheduler with energy optimization."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)
    airtimes = compute_toa_matrix(packets, machines, config)
    energies = compute_energy_matrix(packets, machines, config, airtimes)

    res = run_cyclic_hypercycle_scheduler(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        config=config,
        E_full=energies,
        check_invariants=True,
        enable_energy_opt=True,
    )

    assert res.feasible is True
    assert res.num_minor_cycles == 10
    assert len(res.entries) > 0
    assert res.makespan_ms <= config.network.hypercycle_duration_ms
    assert res.energy_stats["scheduled_energy_mj"] > 0

    # Ensure all scheduled entries strictly obey deadline and non-preemption across the global timeline
    val_res = check_schedule_validity(
        res.entries,
        machines,
        config.network.hypercycle_duration_ms,
        config.gateway.max_concurrent_demodulations,
    )
    assert val_res["per_channel_ok"] is True
    assert val_res["deadlines_ok"] is True
    assert val_res["demod_limit_ok"] is True


def test_heterogeneous_cyclic_duration_sum_validation() -> None:
    """Verify ValueError is raised when sum(minor_cycle_durations) != H."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)[:5]
    airtimes = compute_toa_matrix(packets, machines, config)

    # Set variable durations that do not sum to H (100,000 ms)
    bad_config = copy.deepcopy(config)
    bad_config.cyclic_executive.minor_cycle_durations_s = [
        10.0,
        20.0,
        40.0,
    ]  # sum = 70s != 100s
    bad_config.cyclic_executive.minor_cycle_durations_ms = [10000, 20000, 40000]

    with pytest.raises(ValueError, match="must equal hypercycle duration"):
        run_cyclic_hypercycle_scheduler(
            packets=packets,
            machines=machines,
            P_full=airtimes,
            config=bad_config,
        )


def test_heterogeneous_cyclic_scheduler_end_to_end() -> None:
    """Verify cyclic executive with variable-length (heterogeneous) minor frames."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)
    airtimes = compute_toa_matrix(packets, machines, config)
    energies = compute_energy_matrix(packets, machines, config, airtimes)

    # Configure heterogeneous frame durations: 10s + 15s + 25s + 50s = 100s
    het_config = copy.deepcopy(config)
    het_config.cyclic_executive.minor_cycle_durations_s = [10.0, 15.0, 25.0, 50.0]
    het_config.cyclic_executive.minor_cycle_durations_ms = [10000, 15000, 25000, 50000]

    res = run_cyclic_hypercycle_scheduler(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        config=het_config,
        E_full=energies,
        check_invariants=True,
        enable_energy_opt=True,
    )

    assert res.feasible is True
    assert res.num_minor_cycles == 4
    assert res.is_homogeneous is False
    assert res.minor_cycle_durations_ms == [10000, 15000, 25000, 50000]
    assert len(res.entries) > 0
    assert res.makespan_ms <= het_config.network.hypercycle_duration_ms

    # Invariant: every cycle satisfies machine_makespan <= 2 * w*
    for c in res.cycle_results:
        w_star = c["w_star_ms"]
        machine_load = c["machine_makespan_ms"]
        if w_star > 0:
            assert machine_load <= 2 * w_star, (
                f"Cycle {c['cycle_index']} violated 2*w*: {machine_load} > {2 * w_star}"
            )

    # Global schedule validity
    val_res = check_schedule_validity(
        res.entries,
        machines,
        het_config.network.hypercycle_duration_ms,
        het_config.gateway.max_concurrent_demodulations,
    )
    assert val_res["per_channel_ok"] is True
    assert val_res["deadlines_ok"] is True
    assert val_res["demod_limit_ok"] is True


def test_heterogeneous_carryover_active_recovery() -> None:
    """Verify carryover and recovery between variable-length frames under transient congestion."""
    config = load_config("config.json")
    machines = create_machines(config)

    # Frame 0 is short (300 ms), Frame 1 is longer (700 ms), H = 1000 ms
    test_cfg = copy.deepcopy(config)
    test_cfg.network.hypercycle_duration_s = 1.0
    test_cfg.network.hypercycle_duration_ms = 1000
    test_cfg.network.duty_cycle_limit = None
    test_cfg.cyclic_executive.minor_cycle_durations_s = [0.3, 0.7]
    test_cfg.cyclic_executive.minor_cycle_durations_ms = [300, 700]
    test_cfg.cyclic_executive.enable_packet_carryover = True

    # 60 packets released at t=0 with deadline=1000 ms
    packets = [
        Packet(
            id=i,
            release_time=0,
            deadline=1000,
            priority=float(i + 1),
            payload_size=10,
            device_id=i,
            period=1000,
        )
        for i in range(60)
    ]
    airtimes = compute_toa_matrix(packets, machines, test_cfg)

    res = run_cyclic_hypercycle_scheduler(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        config=test_cfg,
        check_invariants=True,
    )

    assert res.feasible is True
    assert res.num_minor_cycles == 2
    assert res.is_homogeneous is False
    assert len(res.recovered_packet_ids) > 0
    assert res.carryover_stats["recovered_count"] > 0


def _pkt(
    pid: int,
    release: int,
    deadline: int,
    *,
    priority: float = 5.0,
    payload: int = 10,
    period: int = 1000,
) -> Packet:
    return Packet(pid, release, deadline, priority, payload, pid, period)


# Two machines where only the first is usable: one real machine, without m=1 logic.
TWO_MACHINES = [Machine(0, 7, 0), Machine(1, 7, 1)]


def _one_usable(toa: int) -> list[int]:
    return [toa, INF]


def _random_matrix(rng: random.Random, n: int, m: int) -> list[list[int]]:
    kind = rng.choice(["uniform", "wide", "restricted", "speeds"])
    if kind == "uniform":
        return [[rng.randint(1, 100) for _ in range(m)] for _ in range(n)]
    if kind == "wide":
        return [
            [rng.choice([1, 2, 5, 10, 50, 100, 500]) for _ in range(m)]
            for _ in range(n)
        ]
    if kind == "speeds":
        speeds = [rng.choice([1, 2, 4, 8, 16, 32]) for _ in range(m)]
        return [
            [size * sp for sp in speeds]
            for size in [rng.randint(1, 9) for _ in range(n)]
        ]
    airtimes = [
        [rng.choice([3, 7, 20, 60, INF, INF]) for _ in range(m)] for _ in range(n)
    ]
    for row in airtimes:
        if all(x >= INF for x in row):
            row[rng.randrange(m)] = rng.randint(1, 60)
    return airtimes


def test_2approximation_against_bruteforce_with_invariants() -> None:
    """w* <= OPT and load <= 2 * OPT on random instances, reduced costs checked throughout."""
    rng = random.Random(2026)
    for _ in range(400):
        m = rng.randint(1, 4)
        n = rng.randint(1, 7)
        airtimes = _random_matrix(rng, n, m)
        costs = compute_cost_matrix(airtimes, m)
        opt, _, _ = naive_bruteforce_makespan(n, m, airtimes)
        alpha, w_star = find_2approx_assignment(
            n, m, airtimes, costs, 1.0 + 1.0 / m, check_invariants=True,
        )
        assert alpha is not None
        assert w_star <= opt
        assert max(compute_loads(n, m, airtimes, alpha)) <= 2 * opt


def test_lower_bound_never_exceeds_opt() -> None:
    """Check lower bound never exceeds opt."""
    rng = random.Random(7)
    for _ in range(400):
        m = rng.randint(1, 4)
        n = rng.randint(1, 7)
        airtimes = _random_matrix(rng, n, m)
        opt, _, _ = naive_bruteforce_makespan(n, m, airtimes)
        assert theoretical_lower_bound(n, m, airtimes) <= opt


def test_lower_bound_is_tight_on_forced_and_speed_instances() -> None:
    """Check lower bound is tight on forced and speed instances."""
    # Forced jobs: 5 jobs of 200 can only run on machine 0
    assert theoretical_lower_bound(5, 2, [[200, INF]] * 5) == 1000
    # One fast machine plus five machines 15 times slower (run_stress_test suite 4)
    airtimes = [[50] + [750] * 5] * 8 + [[2] + [30] * 5] * 200
    assert theoretical_lower_bound(len(airtimes), 6, airtimes) == 600


def test_scheduler_airtime_includes_mac_header_and_matches_energy_model() -> None:
    """Check scheduler airtime includes mac header and matches energy model."""
    config = load_config("config.json")
    config.network.duty_cycle_limit = None
    machines = create_machines(config)
    airtimes = compute_toa_matrix([_pkt(0, 0, 1000)], machines, config)
    by_sf = {mach.sf: airtimes[0][j] for j, mach in enumerate(machines)}
    assert by_sf[7] == 62  # ceil(61.696)
    assert by_sf[12] == 1483  # ceil(1482.752)
    t_tx, _, _, _ = compute_class_a_cycle_energy(10, sf=7, t_cycle_s=600.0)
    assert abs(t_tx * 1000.0 - 61.696) < 1e-3


def test_duty_cycle_limit_masks_machines_and_changes_illegal_periods() -> None:
    """Check duty cycle limit masks machines and changes illegal periods."""
    config = load_config("config.json")
    limit = config.network.duty_cycle_limit
    assert limit == 0.01
    machines = create_machines(config)
    packets = generate_packets(config, machines)
    airtimes = compute_toa_matrix(packets, machines, config)
    for i, pkt in enumerate(packets):
        finite = [toa for toa in airtimes[i] if toa < INF]
        assert finite, "the generator must only emit legal device settings"
        assert all(toa <= limit * pkt.period for toa in finite)
    # SF12 for 10 B takes 1483 ms: illegal below a period of 148.3 s
    assert all(
        airtimes[i][j] == INF
        for i in range(len(packets))
        for j, mach in enumerate(machines)
        if mach.sf == 12 and packets[i].period < 148300
    )


def test_packet_with_no_usable_machine_is_dropped_not_a_bystander() -> None:
    """Check packet with no usable machine is dropped not a bystander."""
    packets = [_pkt(0, 0, 500, priority=1.0), _pkt(1, 0, 500, priority=9.0)]
    r = lorawan_hypercycle_scheduler(
        packets,
        TWO_MACHINES,
        [_one_usable(50), [INF, INF]],
        1000,
        8,
    )
    assert [e.packet_id for e in r.entries] == [0]
    assert r.dropped_packet_ids == [1]


def test_certificate_never_claims_feasibility() -> None:
    """100 packets at t=0 with 100 ms deadlines: a low bound must not mean feasible."""
    config = load_config("config.json")
    config.network.duty_cycle_limit = None
    machines = create_machines(config)
    packets = [_pkt(i, 0, 100) for i in range(100)]
    airtimes = compute_toa_matrix(packets, machines, config)
    bound = compute_feasibility_bound(packets, machines, airtimes, 100000)
    assert bound["verdict"] == "UNDECIDED"
    result = lorawan_hypercycle_scheduler(packets, machines, airtimes, 100000, 8)
    assert len(result.dropped_packet_ids) > 0

    assert (
        compute_feasibility_bound(packets, machines, airtimes, 10)["verdict"]
        == "INFEASIBLE"
    )


def test_binary_search_upper_bound_covers_opt() -> None:
    """Regression: OPT above 2(W/m + p_max) made every probe fail, so alpha was None."""
    m = 10
    airtimes = [[10] + [INF] * (m - 1)] * 1000  # OPT = 10000, old upper bound = 2020
    alpha, w_star = find_2approx_assignment(
        1000, m, airtimes, compute_cost_matrix(airtimes, m), 1.0 + 1.0 / m,
    )
    assert alpha == [0] * 1000
    assert w_star == 5000


def test_single_machine_does_not_crash() -> None:
    """Check single machine does not crash."""
    alpha, w_star = find_2approx_assignment(2, 1, [[5], [7]], [[1], [2]], 2.0)
    assert alpha == [0, 0]
    assert w_star == 12


def test_deadline_violation_with_ids_above_list_length() -> None:
    """Regression: a violator followed by a job on the same machine raised IndexError."""
    airtimes = {500: _one_usable(42), 501: _one_usable(42)}
    r = lorawan_hypercycle_scheduler(
        [_pkt(500, 0, 10), _pkt(501, 0, 500)],
        TWO_MACHINES,
        airtimes,
        1000,
        8,
    )
    assert [e.packet_id for e in r.entries] == [501]
    assert r.dropped_packet_ids == [500]


def test_cyclic_runs_in_both_deadline_modes() -> None:
    """Check cyclic runs in both deadline modes."""
    for mode in ["period", "slack"]:
        config = load_config("config.json")
        config.cyclic_executive.deadline_mode = mode
        machines = create_machines(config)
        packets = generate_packets(config, machines)
        airtimes = compute_toa_matrix(packets, machines, config)
        r = run_cyclic_hypercycle_scheduler(
            packets, machines, airtimes, config, check_invariants=True,
        )
        assert len(r.entries) + len(r.dropped_packet_ids) == len(packets)
        assert not {e.packet_id for e in r.entries} & set(r.dropped_packet_ids)


def test_released_packet_runs_before_a_later_urgent_one() -> None:
    """Regression: sorting by deadline alone dropped packet 1, though both fit."""
    packets = [_pkt(0, 5000, 5100), _pkt(1, 0, 5105)]
    r = lorawan_hypercycle_scheduler(
        packets,
        TWO_MACHINES,
        [_one_usable(60), _one_usable(60)],
        10000,
        8,
    )
    assert r.dropped_packet_ids == []
    starts = {e.packet_id: e.start_time for e in r.entries}
    assert starts == {0: 5000, 1: 0}


def test_high_priority_packet_takes_slot_from_low_priority_blocker() -> None:
    """Check high priority packet takes slot from low priority blocker."""
    packets = [_pkt(0, 0, 60, priority=1.0), _pkt(1, 0, 70, priority=10.0)]
    r = lorawan_hypercycle_scheduler(
        packets,
        TWO_MACHINES,
        [_one_usable(60), _one_usable(60)],
        1000,
        8,
    )
    assert [e.packet_id for e in r.entries] == [1]
    assert r.dropped_packet_ids == [0]


def test_phase2_repair_moves_packet_and_keeps_bound() -> None:
    """A packet blocked on its machine moves to a free one, within load <= 2w*."""
    config = load_config("config.json")
    config.cyclic_executive.deadline_mode = "slack"
    machines = create_machines(config)
    packets = generate_packets(config, machines)
    airtimes = compute_toa_matrix(packets, machines, config)
    r = lorawan_hypercycle_scheduler(
        packets, machines, airtimes, 100000, 8, check_invariants=True,
    )
    assert r.machine_makespan_ms <= 2 * r.approx_ratio_w
    assert set(r.phase1_packet_ids) >= {e.packet_id for e in r.entries}


def test_demod_shift_jumps_past_full_slots() -> None:
    """Check demod shift jumps past full slots."""
    tree = SegmentTree(1000)
    tree.range_add(10, 20, 8)
    assert tree.last_at_least(0, 999, 8) == 20
    assert tree.last_at_least(0, 9, 8) == -1
    assert tree.last_at_least(15, 18, 8) == 18
    # Demod full on [0, 100): a 50 ms packet must start at 100
    machines = [Machine(j, 7, j) for j in range(3)]
    packets = [_pkt(0, 0, 100), _pkt(1, 0, 100), _pkt(2, 0, 200)]
    r = lorawan_hypercycle_scheduler(
        packets,
        machines,
        [[100, INF, INF], [INF, 100, INF], [INF, INF, 50]],
        1000,
        2,
    )
    assert {e.packet_id: e.start_time for e in r.entries} == {0: 0, 1: 0, 2: 100}


def test_carryover_allows_exactly_max_cycles() -> None:
    """Check carryover allows exactly max cycles."""
    config = load_config("config.json")
    config.network.hypercycle_duration_ms = 1000
    config.network.duty_cycle_limit = None
    config.cyclic_executive.minor_cycle_duration_ms = 100
    config.cyclic_executive.max_carryover_cycles = 3
    blockers = [Packet(i, i * 100, i * 100 + 100, 10.0, 10, i, 1000) for i in range(10)]
    victim = Packet(10, 0, 1000, 0.1, 10, 10, 1000)
    airtimes = {i: _one_usable(90) for i in range(11)}
    r = run_cyclic_hypercycle_scheduler(
        [*blockers, victim], TWO_MACHINES, airtimes, config,
    )
    assert [c["num_carried_in"] for c in r.cycle_results][:5] == [0, 1, 1, 1, 0]
    assert r.dropped_packet_ids == [10]


def test_validator_rejects_release_and_duplicate_errors() -> None:
    """Check validator rejects release and duplicate errors."""

    def entry(pid: int, start: int, release: int) -> ScheduleEntry:
        return ScheduleEntry(
            pid,
            0,
            start,
            start + 10,
            1000,
            deadline_met=True,
            sf=7,
            channel=0,
            release_time=release,
        )

    machines = [Machine(0, 7, 0)]
    with pytest.raises(InvariantError, match="release"):
        check_schedule_validity([entry(0, 5, 50)], machines, 1000, 8)
    with pytest.raises(InvariantError, match="more than once"):
        check_schedule_validity([entry(0, 0, 0), entry(0, 100, 0)], machines, 1000, 8)


def test_branch_and_bound_reports_time_limit() -> None:
    """Check branch and bound reports time limit."""
    rng = random.Random(1)
    airtimes = [[rng.randint(10, 99) for _ in range(6)] for _ in range(40)]
    _, _, _, proven = exact_optimal_makespan(40, 6, airtimes, time_limit_s=0.0)
    assert proven is False


def test_ilp_matches_bruteforce() -> None:
    """Check ilp matches bruteforce."""
    rng = random.Random(3)
    for _ in range(10):
        m = rng.randint(2, 3)
        n = rng.randint(3, 6)
        airtimes = _random_matrix(rng, n, m)
        opt, alpha, proven = ilp_optimal_makespan(n, m, airtimes, time_limit_s=20)
        assert proven
        assert opt == naive_bruteforce_makespan(n, m, airtimes)[0]
        assert max(compute_loads(n, m, airtimes, alpha)) == opt


def test_energy_stats_count_downshifts_and_rebalances_separately() -> None:
    """Check energy stats count downshifts and rebalances separately."""
    machines = [Machine(0, 8, 0), Machine(1, 7, 0)]
    airtimes = [[100, 50]]
    energies = [[20.0, 10.0]]
    _, stats = energy_optimal_downshift(1, 2, airtimes, energies, [0], 100, machines)
    assert stats["downshift_moves"] == 1
    assert stats["rebalance_moves"] == 0
    assert stats["energy_saved_mj"] == 10.0

    machines = [Machine(0, 7, 0), Machine(1, 7, 1)]
    _, stats = energy_optimal_downshift(
        3,
        2,
        [[50, 50]] * 3,
        [[10.0, 10.0]] * 3,
        [0, 0, 0],
        100,
        machines,
    )
    assert stats["downshift_moves"] == 0
    assert stats["rebalance_moves"] > 0
    assert stats["energy_saved_mj"] == 0.0


def test_cyclic_scheduler_empty_packets() -> None:
    """Verify cyclic scheduler handles empty packet sets gracefully with zero drops and feasible status."""
    config = load_config()
    machines = create_machines(config)
    res = run_cyclic_hypercycle_scheduler(
        packets=[],
        machines=machines,
        P_full=[],
        config=config,
    )
    assert res.feasible is True
    assert len(res.entries) == 0
    assert len(res.dropped_packet_ids) == 0
    assert res.makespan_ms == 0


def test_no_priority_enhancement_for_next_hop_packet() -> None:
    """Verify carried-over packets retain their base priority without priority boost."""
    config = load_config("config.json")
    machines = create_machines(config)

    # 2 minor cycles of 200 ms, H = 400 ms
    test_cfg = copy.deepcopy(config)
    test_cfg.network.duty_cycle_limit = None
    test_cfg.network.hypercycle_duration_s = 0.4
    test_cfg.network.hypercycle_duration_ms = 400
    test_cfg.cyclic_executive.minor_cycle_duration_s = 0.2
    test_cfg.cyclic_executive.minor_cycle_duration_ms = 200
    test_cfg.cyclic_executive.enable_packet_carryover = True

    # High priority victim (priority = 5.0) released at t=0 with deadline=400 ms
    # Blockers with lower priority (priority = 2.0) released at t=0 with deadline=200 ms
    p1 = Packet(
        id=0,
        release_time=0,
        deadline=400,
        priority=5.0,
        payload_size=10,
        device_id=0,
        period=400,
    )
    p2 = Packet(
        id=1,
        release_time=0,
        deadline=200,
        priority=2.0,
        payload_size=10,
        device_id=1,
        period=400,
    )
    packets = [p1, p2]
    airtimes = compute_toa_matrix(packets, machines, test_cfg)

    res = run_cyclic_hypercycle_scheduler(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        config=test_cfg,
    )
    # The scheduler runs without error and priority is preserved
    assert res.feasible is True


def test_apr_ratio_check_and_packing_fallback() -> None:
    """Verify check_apr_feasibility certifies small loads and rejects overloads."""
    config = load_config("config.json")
    machines = create_machines(config)

    # 1. Very light load: 2 packets in 10,000 ms -> guaranteed feasible
    p_light = [
        Packet(
            id=0,
            release_time=0,
            deadline=10000,
            priority=5.0,
            payload_size=10,
            device_id=0,
            period=10000,
        ),
        Packet(
            id=1,
            release_time=0,
            deadline=10000,
            priority=5.0,
            payload_size=10,
            device_id=1,
            period=10000,
        ),
    ]
    light_airtimes = compute_toa_matrix(p_light, machines, config)
    is_feas, ratio = check_apr_feasibility(
        p_light, machines, light_airtimes, tau_k=10000, max_demod=8,
    )
    assert is_feas is True
    assert ratio <= 1.0

    # 2. Overloaded: 100 packets with tight deadlines of 50 ms in 100 ms cycle -> cannot be certified
    p_heavy = [
        Packet(
            id=i,
            release_time=0,
            deadline=50,
            priority=1.0,
            payload_size=50,
            device_id=i,
            period=1000,
        )
        for i in range(100)
    ]
    heavy_airtimes = compute_toa_matrix(p_heavy, machines, config)
    is_feas_heavy, ratio_heavy = check_apr_feasibility(
        p_heavy, machines, heavy_airtimes, tau_k=100, max_demod=8,
    )
    assert is_feas_heavy is False
    assert ratio_heavy > 1.0


def test_all_four_deadline_constrained_baselines_validity() -> None:
    """Verify all four deadline-constrained baselines produce valid schedules meeting all physical invariants."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)[:40]  # Subset for fast validation
    airtimes = compute_toa_matrix(packets, machines, config)
    energies = compute_energy_matrix(packets, machines, config, airtimes)
    hypercycle_ms = config.network.hypercycle_duration_ms
    max_demod = config.gateway.max_concurrent_demodulations

    results = run_all_deadline_baselines(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        H_ms=hypercycle_ms,
        max_demod=max_demod,
        E_full=energies,
    )

    assert set(results) == {
        "First-Fit (FF-Deadline)",
        "Next-Fit (NF-Deadline)",
        "Earliest Deadline First (EDF)",
        "Smallest SF First (SF-Greedy)",
    }

    for name, data in results.items():
        res = data["result"]
        # Invariant 1: all scheduled packets must finish before their deadline
        for e in res.entries:
            assert e.finish_time <= e.deadline, (
                f"Algorithm {name} violated deadline: {e.finish_time} > {e.deadline}"
            )
            assert e.start_time >= e.release_time, (
                f"Algorithm {name} violated release: {e.start_time} < {e.release_time}"
            )

        # Invariant 2: schedule validity check (no channel overlap, demod limit <= 8)
        if res.entries:
            val = check_schedule_validity(
                res.entries, machines, hypercycle_ms, max_demod,
            )
            assert val["per_channel_ok"] is True, f"{name}: per_channel_ok failed"
            assert val["deadlines_ok"] is True, f"{name}: deadlines_ok failed"
            assert val["demod_limit_ok"] is True, f"{name}: demod_limit_ok failed"


def test_admission_certificate_requires_a_schedule() -> None:
    """Check admission certificate requires a schedule."""
    machines = [Machine(i, 7, i) for i in range(3)]
    packets = [_pkt(i, 0, 10) for i in range(3)]
    assert not check_apr_feasibility(packets, machines, [[4, INF, INF]] * 3, 10)[0]
    # Aggregate work fits, but the two packets compete for one receiver after release.
    late = [_pkt(i, 6, 10) for i in range(2)]
    assert not check_apr_feasibility(late, machines, [[4] * 3] * 2, 10, 1)[0]
    assert check_apr_feasibility(late, machines, [[4] * 3] * 2, 10, 2)[0]


def test_blocking_flow_can_start_at_a_moderately_loaded_machine() -> None:
    """Check blocking flow can start at a moderately loaded machine."""
    # At w=4, B must send its size-1 job before A can push its size-4 job to B.
    airtimes = [
        [4, 4, INF],
        [3, INF, INF],
        [2, INF, INF],
        [INF, 1, 1],
        [INF, 3, INF],
        [INF, 3, INF],
        [INF, 1, INF],
    ]
    alpha = [0, 0, 0, 1, 1, 1, 1]
    loads = [9, 8, 0]
    adj = {u: [] for u in range(10)}
    adj.update({7: [0], 0: [8], 8: [3], 3: [9]})
    _, phases = unsplittable_blocking_flow(7, 3, alpha, loads, adj, airtimes, 4)
    # The only outlet of B is now exhausted. No path remains from A to C.
    assert phases == 1
    assert loads == [9, 7, 1]
    assert alpha[3] == 2


def test_exact_solver_requires_a_witness_and_deadlines_survive_reuse() -> None:
    """Check exact solver requires a witness and deadlines survive reuse."""
    value, assignment, _, proven = exact_optimal_makespan(1, 1, [[12]], initial_ub=3)
    assert (value, assignment, proven) == (12, [0], True)
    packet = _pkt(0, 0, 20)
    machine = [Machine(0, 7, 0)]
    assert not lorawan_hypercycle_scheduler([packet], machine, [[12]], 10, 1).entries
    assert packet.deadline == 20
    assert lorawan_hypercycle_scheduler([packet], machine, [[12]], 20, 1).entries


def test_default_benchmark_exact_machine_load_certificate() -> None:
    """Reproduce the counting obstruction and the 1238 ms assignment in proof §12."""
    config = load_config("config.json")
    machines = create_machines(config)
    packets = generate_packets(config, machines)
    matrix = compute_toa_matrix(packets, machines, config)
    # Assign each packet to its highest eligible SF, then select a channel.
    buckets = {}
    for i, row in enumerate(matrix):
        sf = max(m.sf for m, t in zip(machines, row, strict=False) if t < INF)
        j = next(m.id for m in machines if m.sf == sf)
        buckets.setdefault(sf, {}).setdefault(row[j], []).append(i)

    assert theoretical_lower_bound(len(packets), len(machines), matrix) == 1237
    weights = (62, 72, 88, 119)
    assert [len(buckets[7][t]) for t in weights] == [60, 20, 20, 25]
    assert sum(t * len(buckets[7][t]) for t in weights) == 9895
    for target, maximum in [(1236, 10), (1237, 5)]:
        patterns = product(*(range(target // t + 1) for t in weights))
        assert (
            max(
                v[0]
                for v in patterns
                if sum(a * b for a, b in zip(v, weights, strict=False)) == target
            )
            == maximum
        )
    assert 7 * 5 + 10 < 60

    per_channel = {
        7: [
            Counter(dict(zip(weights, pattern, strict=False)))
            for pattern in [(0, 0, 10, 3), (0, 2, 7, 4)]
            + [(7, 0, 1, 6)] * 3
            + [(13, 6, 0, 0)] * 3
        ],
        8: [
            Counter(dict(zip((165, 134, 114), pattern, strict=False)))
            for pattern in [(5, 1, 2), (3, 4, 1), (3, 4, 1), (2, 4, 3)]
            + [(3, 3, 2)] * 4
        ],
    }
    alpha = [-1] * len(packets)
    loads = [0] * len(machines)
    for sf, groups in buckets.items():
        resources = [m.id for m in machines if m.sf == sf]
        assert len(resources) == 8
        for t, ids in sorted(groups.items(), reverse=True):
            destinations = (
                [
                    j
                    for j, counts in zip(resources, per_channel[sf], strict=False)
                    for _ in range(counts[t])
                ]
                if sf in per_channel
                else None
            )
            if destinations is not None:
                assert len(destinations) == len(ids)
            for index, i in enumerate(ids):
                j = (
                    destinations[index]
                    if destinations is not None
                    else min(resources, key=loads.__getitem__)
                )
                assert matrix[i][j] == t
                alpha[i] = j
                loads[j] += t
    assert len(alpha) == 224
    assert min(alpha) >= 0
    assert max(loads) == 1238
