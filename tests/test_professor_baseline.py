"""Verify professor baseline frame simulations."""

import json
import subprocess
import sys
from fractions import Fraction
from math import lcm

import pytest

from config_loader import load_config
from professor_baseline import (
    FULL_PERIOD_GRID,
    SLOT_SECONDS,
    Stream,
    generate_streams,
    inspect_frame,
    multicast_ack_seconds,
    schedule_retries,
    simulate_frames,
)


def test_shifted_populations_keep_a_legal_anchor_and_periods() -> None:
    """Check shifted populations keep a legal anchor and periods."""
    for rho in (-1, -0.25, 0, 0.25, 1):
        streams = generate_streams(100, 42, rho)
        assert streams == generate_streams(100, 42, rho)
        assert len(streams) == 100
        assert min(s.period_s for s in streams) == 100
        assert all(
            100 * SLOT_SECONDS[s.minimum_sf] <= s.period_s <= 1000 for s in streams
        )
        if rho == 1:
            assert min(s.minimum_sf for s in streams) >= 8
        if rho == -1:
            assert max(s.minimum_sf for s in streams) <= 11


def test_frame_metrics_against_explicit_hyperperiod_counts() -> None:
    """Check frame metrics against explicit hyperperiod counts."""
    streams = [Stream(7, 100), Stream(10, 200), Stream(12, 400)]
    report = inspect_frame(streams, 2, 8)
    assert report["hyperperiod_s"] == 400
    assert report["offered_utilization_hyperperiod"] == float(
        Fraction(4 + 4 + 4, 8 * 4 * 91),
    )
    entries = report["schedule"]
    assert sorted(e["node"] for e in entries) == [0, 1, 2]
    busy = set()
    for entry in entries:
        stream = streams[entry["node"]]
        assert 2 <= entry["start_s"] < entry["end_s"] <= 93
        assert entry["sf"] >= stream.minimum_sf
        assert entry["end_s"] - entry["start_s"] == SLOT_SECONDS[entry["sf"]]
        busy.update(range(entry["start_s"], entry["end_s"]))
    assert report["first_frame_tdma_utilization"] == len(busy) / 91


def test_late_release_waits_for_next_frame_and_keeps_deadline() -> None:
    """Check late release waits for next frame and keeps deadline."""
    report = simulate_frames([Stream(7, 196)], 2, 1, 3)
    assert [
        (e["release_s"], e["start_s"], e["deadline_s"]) for e in report["schedule"]
    ] == [
        (0, 2, 196),
        (196, 202, 392),
    ]
    assert report["frame_results"][1]["pending"] == 1
    assert report["occupied_slots"] == 2
    assert report["actual_tdma_utilization"] == 2 / 273


def test_overload_distinguishes_expired_and_still_pending() -> None:
    """Check overload distinguishes expired and still pending."""
    # One available TDMA second per frame on a single receiver.
    report = simulate_frames([Stream(7, 100)] * 3 + [Stream(12, 400)], 92, 1, 2)
    assert report["released"] == 7
    assert report["scheduled"] == 2
    assert report["missed"] == 4
    assert report["pending_at_end"] == 1


def test_fault_budgets_overlap_and_delivery_across_frames() -> None:
    """Check fault budgets overlap and delivery across frames."""
    streams = generate_streams(100, 17, 0)
    for alpha in (0, 0.2, 1):
        report = simulate_frames(streams, 2, 8, 5, alpha, 17)
        affected = set()
        for f in report["frame_results"]:
            start = 100 * f["frame"] + 2
            for begin, end in f["interference_bursts_s"]:
                assert start <= begin < end <= start + 91
                assert end - begin in (1, 2, 4)
                slots = range(begin, end)
                assert affected.isdisjoint(slots)
                affected.update(slots)
        assert len(affected) == report["interference_slots"] == round(alpha * 455)
        for entry in report["schedule"]:
            assert entry["first_attempt_delivered"] == affected.isdisjoint(
                range(entry["start_s"], entry["end_s"]),
            )
        assert (
            report["first_attempt_failed"] + report["first_attempt_delivered"]
            == report["scheduled"]
        )
        if alpha == 1:
            assert report["first_attempt_delivered"] == 0
        if alpha == 0:
            assert report["first_attempt_failed"] == 0


def test_retries_fit_deadline_duty_cycle_and_frame() -> None:
    """Check retries fit deadline duty cycle and frame."""
    streams = [Stream(12, 800), Stream(7, 100)]
    for window in (0, 5, 10, 15):
        r = simulate_frames(
            streams, 2 if window else 0, 1, 1, alpha=1, retx_seconds=window,
        )
        assert r["first_attempt_delivered"] == 0
        assert r["delivered"] == int(window > 0)
        if window:
            (retry,) = r["retry_schedule"]
            assert retry["node"] == 0
            assert 100 - window + 1 <= retry["start_s"] < retry["end_s"] <= 100
            assert retry["end_s"] - retry["start_s"] == 4


def test_retries_serialize_shared_resources_and_respect_deadlines() -> None:
    """Check retries serialize shared resources and respect deadlines."""
    streams = [Stream(7, 200)] * 4
    failed = [
        {
            "node": i,
            "release_s": 0,
            "start_s": i,
            "end_s": i + 1,
            "sf": 7,
            "channel": i % 2,
            "deadline_s": 96 if i == 0 else 200,
        }
        for i in range(4)
    ]
    retries = schedule_retries(failed, streams, 95, 100, 1)
    assert {r["node"] for r in retries} == {1, 2, 3}
    assert len({r["start_s"] for r in retries}) == 3
    same_pair = [r for r in retries if r["channel"] == 1]
    assert same_pair[1]["start_s"] >= same_pair[0]["end_s"] + 1


def test_radio_energy_accounts_for_failed_attempt_and_sleep() -> None:
    """Check radio energy accounts for failed attempt and sleep."""
    cfg = load_config().energy
    for window in (0, 5):
        report = simulate_frames(
            [Stream(12, 800)], 2 if window else 0, 8, 1, alpha=1, retx_seconds=window,
        )
        energy = report["radio_energy"]
        times = energy["state_seconds"]
        assert times == {
            "first_tx": 4,
            "retry_tx": 4 if window else 0,
            "beacon_rx": 2,
            "ack_rx": 2 if window else 0,
            "backoff_standby": int(bool(window)),
            "sleep": 87 if window else 94,
        }
        expected = (
            (8 if window else 4) * cfg.i_tx_a
            + (4 if window else 2) * cfg.i_rx_a
            + int(bool(window)) * cfg.i_stby_a
            + times["sleep"] * cfg.i_sleep_a
        )
        assert energy["total_j"] == pytest.approx(cfg.supply_voltage_v * expected)
        assert energy["joules_per_delivered"] == (energy["total_j"] if window else None)


def test_bitmap_ack_reservation_and_grid_hyperperiod() -> None:
    """Check bitmap ack reservation and grid hyperperiod."""
    assert [multicast_ack_seconds(n) for n in (100, 104, 105, 250, 500, 750, 1000)] == [
        2,
        2,
        3,
        5,
        10,
        15,
        20,
    ]
    for rho in (-1, 0, 1):
        streams = generate_streams(100, 17, rho, full_period_grid=True)
        assert min(s.period_s for s in streams) == 100
        assert 2000 % lcm(*(s.period_s for s in streams)) == 0
        assert all(
            s.period_s in FULL_PERIOD_GRID
            and s.period_s >= 100 * SLOT_SECONDS[s.minimum_sf]
            for s in streams
        )


def test_cli_horizon_and_period_distribution_are_independent() -> None:
    """Check cli horizon and period distribution are independent."""
    args = [sys.executable, "professor_baseline.py", "--nodes", "100", "--seed", "42"]
    for grid in ("unrestricted", "five-period"):
        streams = generate_streams(100, 42, 0, full_period_grid=grid == "five-period")
        expected = lcm(*(s.period_s for s in streams))
        for horizon in (["--frames", "1"], ["--full-hyperperiod"]):
            output = subprocess.check_output(
                [*args, "--period-grid", grid, "--describe-workload", *horizon],
            )
            assert json.loads(output)["hyperperiod_s"] == expected
    assert (
        json.loads(subprocess.check_output([*args, "--describe-workload"]))[
            "period_grid"
        ]
        == "unrestricted"
    )
