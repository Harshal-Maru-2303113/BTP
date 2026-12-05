"""Regression witnesses for scheduling, result metrics, and independent verification."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from baselines import baseline_earliest_deadline_first
from config_loader import load_config
from data_structures import INF, Machine, Packet, ScheduleEntry
from lorawan_energy import compute_energy_matrix
from lorawan_toa import compute_toa_matrix
from output_writer import write_schedule
from packet_generator import create_machines, generate_packets
from scheduler.cyclic_hypercycle_wrapper import run_cyclic_hypercycle_scheduler
from scheduler.lorawan_scheduler import lorawan_hypercycle_scheduler
from segment_tree import SegmentTree
from validator import bruteforce_comparator as comparator
from validator.invariant_checker import InvariantError, check_schedule_validity


def packet(i, release=0, deadline=10, priority=1, payload=10):
    return Packet(i, release, deadline, priority, payload, i, 100_000)


def machines(n):
    return [Machine(j, 7, j) for j in range(n)]


def test_receiver_wait_reconsiders_edf_at_dispatch():
    packets = [packet(0, 0, 4), packet(1, 0, 10), packet(2, 1, 5)]
    durations = [[4, INF], [INF, 4], [INF, 1]]
    result = lorawan_hypercycle_scheduler(packets, machines(2), durations, 10, 1, check_invariants=True)
    assert [(e.packet_id, e.start_time, e.finish_time) for e in result.entries] == [
        (0, 0, 4), (2, 4, 5), (1, 5, 9),
    ]


def test_drop_retains_remote_packet_outside_saturated_interval():
    packets = [packet(0, 0, 3, 3), packet(1, 0, 2, 4), packet(2, 3, 4, 1), packet(3, 1, 5, 2)]
    durations = [[3, INF, INF], [INF, 2, INF], [INF, INF, 1], [4, INF, INF]]
    result = lorawan_hypercycle_scheduler(packets, machines(3), durations, 10, 2, check_invariants=True)
    assert result.dropped_packet_ids == [3]
    assert {e.packet_id for e in result.entries} == {0, 1, 2}


@pytest.mark.parametrize(("durations", "expected"), [([], True), ([[4]], True), ([[4], [4]], False)])
def test_feasible_means_all_offered_packets_admitted(durations, expected):
    cfg = load_config()
    cfg.network.hypercycle_duration_ms = cfg.cyclic_executive.minor_cycle_duration_ms = 5
    cfg.cyclic_executive.minor_cycle_durations_ms = []
    cfg.gateway.max_concurrent_demodulations = 1
    packets = [packet(i, deadline=5) for i in range(len(durations))]
    resources = machines(1)
    for result in (
        baseline_earliest_deadline_first(packets, resources, durations, 5, 1),
        lorawan_hypercycle_scheduler(packets, resources, durations, 5, 1, check_invariants=True),
        run_cyclic_hypercycle_scheduler(packets, resources, durations, cfg, check_invariants=True),
    ):
        assert result.feasible is expected


def test_machine_load_across_frames():
    cfg = load_config()
    cfg.network.hypercycle_duration_ms = 10
    cfg.cyclic_executive.minor_cycle_durations_ms = [5, 5]
    packets = [packet(0, 0, 5), packet(1, 5, 10)]
    result = run_cyclic_hypercycle_scheduler(packets, machines(1), [[4], [4]], cfg)
    assert (result.machine_makespan_ms, result.peak_frame_machine_load_ms) == (8, 4)


def test_matrix_builders_order_by_id_and_subsets_reuse_full_rows():
    cfg = load_config()
    packets = [packet(1, deadline=80, payload=50), packet(0, deadline=300)]
    resources = machines(1)
    airtimes = compute_toa_matrix(packets, resources, cfg)
    assert airtimes == [[62], [119]]
    energies = compute_energy_matrix(packets, resources, cfg, airtimes)
    assert energies == compute_energy_matrix(packets[::-1], resources, cfg, airtimes)
    result = lorawan_hypercycle_scheduler(packets[:1], resources, airtimes, 300, 1, check_invariants=True, E_full=energies)
    assert result.dropped_packet_ids == [1]
    for invalid in (packets[:1], [packets[0], packets[0]], [replace(packets[0], id=-1)]):
        with pytest.raises(ValueError, match="packet IDs"):
            compute_toa_matrix(invalid, resources, cfg)
        with pytest.raises(ValueError, match="packet IDs"):
            compute_energy_matrix(invalid, resources, cfg, airtimes)


@pytest.mark.parametrize(("edits", "duration", "drops"), [
    ({"packet_id": 99}, 2, []),
    ({"release_time": 1}, 2, []),
    ({"deadline": 7}, 2, []),
    ({"finish_time": 5}, 2, []),
    ({"deadline_met": False}, 2, []),
    ({}, INF, []),
    ({}, 2, [0]),
    ({}, 2, [5]),
])
def test_verifier_uses_original_workload(edits, duration, drops):
    entry = ScheduleEntry(0, 0, 2, 4, 8, deadline_met=True, sf=7, channel=0, release_time=2)
    with pytest.raises(InvariantError):
        check_schedule_validity(
            [replace(entry, **edits)], machines(1), 10, 1,
            packets=[packet(0, 2, 8)], P_full=[[duration]], dropped_packet_ids=drops,
        )


def test_signed_segment_tree_maximum():
    tree = SegmentTree(3)
    tree.range_add(0, 2, -3)
    tree.range_add(1, 1, -2)
    assert tree.range_max(0, 0) == -3
    assert tree.range_max(1, 1) == -5
    assert tree.range_max(-5, -1) == 0


def test_exact_search_deeper_than_python_stack():
    durations = [[d, d] for d in [4500, 4500, 3000, 3000, 3000] + [1] * 1100]
    value, assignment, _, _ = comparator.exact_optimal_makespan(len(durations), 2, durations, time_limit_s=0.3)
    loads = [sum(row[j] for row, assigned in zip(durations, assignment, strict=True) if assigned == j) for j in range(2)]
    assert value == max(loads)


def test_timeout_reports_ratio_bounds(monkeypatch):
    durations = [[v, v] for v in [3, 3, 2, 2, 2]]
    original = comparator.exact_optimal_makespan
    monkeypatch.setattr(comparator, "create_machines", lambda _cfg: machines(2))
    monkeypatch.setattr(comparator, "generate_packets", lambda *_: [packet(i) for i in range(5)])
    monkeypatch.setattr(comparator, "compute_toa_matrix", lambda *_: durations)
    monkeypatch.setattr(comparator, "exact_optimal_makespan", lambda n, m, P, **_: original(n, m, P, time_limit_s=0))
    row, = comparator.run_makespan_comparison_benchmark()
    assert row["opt_proven"] is False and row["guarantee_satisfied"] is None
    assert row["opt_makespan_ms"] is None and row["approx_ratio"] is None
    assert row["incumbent_makespan_ms"] == 7
    assert row["ratio_lower_bound"] <= 2 <= row["ratio_upper_bound"]


def test_comparator_reads_selected_schedule_and_rejects_stale_input(tmp_path):
    raw = json.loads(Path("config.json").read_text())
    raw["network"].update(num_channels=1, spreading_factors=[7])
    raw["traffic"].update(num_end_devices=1, periods_s=[100])
    config_path = tmp_path / "case.json"
    for payload, expected in ((10, 62), (50, 119)):
        raw["output"]["schedule_file"] = str(tmp_path / f"case-{payload}.json")
        raw["traffic"]["payload_sizes_bytes"] = [payload]
        config_path.write_text(json.dumps(raw))
        cfg = load_config(str(config_path))
        resources = create_machines(cfg)
        packets = generate_packets(cfg, resources)
        matrix = compute_toa_matrix(packets, resources, cfg)
        result = baseline_earliest_deadline_first(packets, resources, matrix, cfg.network.hypercycle_duration_ms, 1)
        write_schedule(result, cfg.output.schedule_file)
        row = comparator.compare_scheduled_packets_opt(str(config_path))
        assert row["sched_machine_makespan_ms"] == row["best_makespan_ms"] == expected
    raw["output"]["schedule_file"] = str(tmp_path / "case-10.json")
    config_path.write_text(json.dumps(raw))
    with pytest.raises(InvariantError):
        comparator.compare_scheduled_packets_opt(str(config_path))
