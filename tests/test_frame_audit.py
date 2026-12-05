"""Regression checks for frame-study evidence, checkpoints and abstract cycle energy."""

import csv
import itertools
from math import lcm
from pathlib import Path
from statistics import median

import pytest

from benchmark_professor_calendars import construct, verify
from benchmark_professor_energy import write_paired_comparison
from benchmark_professor_hyperperiod import model_fingerprint, read_checkpoint, row_checksum, save_checkpoint
from config_loader import load_config
from data_structures import Machine, Packet
from lorawan_energy import compute_class_a_cycle_energy, compute_energy_matrix
from lorawan_toa import compute_toa_matrix
from professor_baseline import Stream, generate_streams, multicast_ack_seconds
from scheduler.lorawan_scheduler import lorawan_hypercycle_scheduler


def test_real_and_synthetic_transmit_time() -> None:
    cfg = load_config()
    sf7 = [Machine(0, 7, 0)]
    packets = [Packet(i, 0, 100000, 1, size, i, 100000) for i, size in enumerate((10, 50))]
    cfg.toa_mode = "synthetic"
    slots = compute_toa_matrix(packets, sf7, cfg)
    assert slots == [[50], [50]]
    energy = compute_energy_matrix(packets, sf7, cfg, slots)
    expected = compute_class_a_cycle_energy(10, 7, 100, modeled_tx_s=0.05)[2] * 1000
    assert [r[0] for r in energy] == pytest.approx([expected, expected])
    cfg.toa_mode = "real"
    real_slots = compute_toa_matrix(packets, sf7, cfg)
    real_costs = compute_energy_matrix(packets, sf7, cfg, real_slots)
    assert real_slots[1][0] > real_slots[0][0] and real_costs[1][0] > real_costs[0][0]


@pytest.mark.parametrize(("period", "fits_both"), [(1000, False), (10000, True)])
def test_gateway_schedule_and_downlink_window_scope(period: int, fits_both: bool) -> None:
    packets = [Packet(i, i * period, (i + 1) * period, 1, 10, 0, period) for i in range(4)]
    machines = [Machine(0, 7, 0)]
    result = lorawan_hypercycle_scheduler(packets, machines, [[62]] * 4, 4 * period, 1, check_invariants=True)
    assert len(result.entries) == 4
    entries = sorted(result.entries, key=lambda entry: entry.start_time)
    for prev, current in itertools.pairwise(entries):
        gap = current.start_time - prev.finish_time
        assert (gap >= 1030) is fits_both  # modeled first-window reception
        assert (gap >= 2030) is fits_both  # second window also expires


def test_published_energy_pairs(tmp_path: Path) -> None:
    with Path("output/professor_retry_energy.csv").open(newline="") as source:
        rows = list(csv.DictReader(source))
    path = tmp_path / "pairs.csv"
    change = write_paired_comparison(rows, path)
    assert change == pytest.approx(0.0115068782)
    with path.open(newline="") as source:
        pairs = list(csv.DictReader(source))
    assert len(pairs) == 5
    assert sum(float(r["change_j_per_delivery"]) > 0 for r in pairs) == 3
    assert all(float(r["change_delivery_pp"]) > 0 for r in pairs)
    assert median(float(r["j_per_delivery_0s"]) for r in pairs) == pytest.approx(0.7724946)
    assert median(float(r["j_per_delivery_5s"]) for r in pairs) == pytest.approx(0.7589107)


def test_grid_calendar_matches_all_source_releases() -> None:
    streams = generate_streams(1000, 42, 0, full_period_grid=True)
    horizon = lcm(*(stream.period_s for stream in streams))
    ack = multicast_ack_seconds(len(streams))
    entries = construct(streams, horizon, ack)
    assert verify(streams, horizon, ack, entries) == (6266, 0, 0)
    with pytest.raises(ValueError, match="Duplicate"):
        verify(streams, horizon, ack, [*entries, entries[0]])


def test_calendar_distinguishes_pending_from_expired() -> None:
    streams = [Stream(7, 196)]
    entries = construct(streams, 200, 2)
    assert verify(streams, 200, 2, entries) == (2, 0, 1)
    assert verify(streams, 200, 2, []) == (2, 1, 1)


def test_resume_checks_schema_provenance_and_counts(tmp_path: Path) -> None:
    path = tmp_path / "study.csv"
    fingerprint = model_fingerprint()
    with Path("output/professor_hyperperiod.csv").open(newline="") as source:
        archived = next(csv.DictReader(source))
    row = {**archived, "model_sha256": fingerprint}
    case = (row["profile"], int(row["nodes"]), int(row["seed"]))
    row["row_sha256"] = row_checksum(row)
    save_checkpoint(path, {case: row})
    assert set(read_checkpoint(path, [case], fingerprint)) == {case}
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        read_checkpoint(path, [case], "other-model")
    row["delivered"] = "0"
    save_checkpoint(path, {case: row})
    with pytest.raises(ValueError, match="checksum mismatch"):
        read_checkpoint(path, [case], fingerprint)
    row["row_sha256"] = row_checksum(row)
    save_checkpoint(path, {case: row})
    with pytest.raises(ValueError, match="packet conservation"):
        read_checkpoint(path, [case], fingerprint)
    path.write_text("profile,nodes,seed\nfull_grid,100,17\n")
    with pytest.raises(ValueError, match="schema"):
        read_checkpoint(path, [case], fingerprint)
