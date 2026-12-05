"""Matched-policy, dashboard accounting and result publication regressions."""

import json
import sys

import pytest

import benchmark_deadline_stress as stress
import plot_deadline_evaluations as dashboard
import simulate_scaling as scaling
from baselines import baseline_earliest_deadline_first
from config_loader import load_config
from data_structures import Machine, Packet


def test_priority_control_changes_only_equal_deadline_and_release_ties():
    packets = [
        Packet(0, 0, 10, 1, 1, 0, 10),
        Packet(1, 0, 10, 10, 1, 1, 10),
        Packet(2, 1, 10, 20, 1, 2, 10),
        Packet(3, 0, 9, 1, 1, 3, 10),
    ]
    args = dict(packets=packets, machines=[Machine(0, 7, 0)], P_full=[[5]] * 4, H_ms=10)
    assert [e.packet_id for e in baseline_earliest_deadline_first(**args).entries] == [3, 0]
    assert [e.packet_id for e in stress.priority_tied_edf(**args).entries] == [3, 1]


def test_dashboard_records_effective_inputs_and_dropped_packet_energy(monkeypatch):
    config = load_config()
    config.energy.i_sens_a = 0.01
    config.energy.i_sleep_a = 0.001
    seen = []

    def impossible_packet(cfg, machines):
        seen.append((cfg.cyclic_executive.deadline_mode, cfg.traffic.deadline_slack_factor))
        return [Packet(0, 0, 1, 1, 20, 0, 10000)]

    monkeypatch.setattr(dashboard, "generate_packets", impossible_packet)
    results = dashboard.run_experiments([1], config)
    for mode, observed in zip(results.values(), seen, strict=True):
        effective = mode["effective_configs"][0]
        assert (effective["cyclic_executive"]["deadline_mode"], effective["traffic"]["deadline_slack_factor"]) == observed
        assert effective["traffic"]["num_end_devices"] == 1
        assert mode["packet_counts"] == [1]
        for measurements in mode["data"].values():
            assert measurements["admitted"] == [0]
            assert measurements["energy"] == [0]
            assert measurements["mj_per_admission"] == [None]
    assert seen == [("period", 1.5), ("slack", 2.0)]


@pytest.mark.parametrize(("metric", "field", "value"), [
    ("makespan", "mean", -1),
    ("runtime", "max", float("inf")),
    ("ratio", "std", True),
    ("makespan", "min", 10**9),
    ("ratio", "mean", float("nan")),
])
def test_scaling_resume_recomputes_invalid_size(tmp_path, metric, field, value, monkeypatch):
    out = tmp_path / "checkpoint.json"
    args = dict(n_values=[2, 3], num_runs=1, num_workers=1, out_file=str(out))
    original = scaling.run_simulations(**args)
    damaged = json.loads(out.read_text())
    damaged["results"]["2"]["algorithms"]["2-Approximation"][metric][field] = value
    out.write_text(json.dumps(damaged))
    evaluated = []
    evaluate_trial = scaling.evaluate_trial

    def evaluate(task):
        evaluated.append(task[0])
        return evaluate_trial(task)

    monkeypatch.setattr(scaling, "evaluate_trial", evaluate)
    repaired = scaling.run_simulations(**args)
    assert evaluated == [2]
    assert repaired["results"]["3"] == original["results"]["3"]
    assert repaired["results"]["2"]["algorithms"]["2-Approximation"]["makespan"] == original["results"]["2"]["algorithms"]["2-Approximation"]["makespan"]


def test_scaling_recomputes_after_fingerprint_change(tmp_path, monkeypatch):
    path = tmp_path / "scaling.json"
    args = dict(n_values=[2], num_runs=1, num_workers=1, out_file=str(path))
    scaling.run_simulations(**args)
    monkeypatch.setattr(scaling, "_study_fingerprint", lambda: "new implementation")
    assert scaling.run_simulations(**args)["implementation_sha256"] == "new implementation"
    assert json.loads(path.read_text())["implementation_sha256"] == "new implementation"


@pytest.mark.parametrize("args", [["--workers", "0"], ["--budget", "nan"], ["--budget", "-1"]])
def test_invalid_deadline_cli_preserves_previous_result(tmp_path, monkeypatch, args):
    path = tmp_path / "complete.csv"
    path.write_bytes(b"previous experiment\n")
    monkeypatch.setattr(sys, "argv", ["stress", "--output", str(path), *args])
    with pytest.raises(SystemExit):
        stress.main()
    assert path.read_bytes() == b"previous experiment\n"


def test_worker_failure_preserves_previous_result(tmp_path, monkeypatch):
    path = tmp_path / "complete.csv"
    path.write_bytes(b"previous experiment\n")
    # A real worker cannot load the config in this empty working directory.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["stress", "--output", str(path), "--workers", "1", "--suite", "extended"])
    with pytest.raises(FileNotFoundError):
        stress.main()
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == b"previous experiment\n"
