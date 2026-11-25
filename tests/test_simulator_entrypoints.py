"""Regression checks for CLI output and scaling checkpoint reuse."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from simulate_scaling import _write_checkpoint, run_simulations


@pytest.mark.parametrize("options", [(), ("--cyclic",)])
def test_cli_writes_schedule_and_statistics(tmp_path: Path, options: tuple[str, ...]) -> None:
    """Both scheduler paths must write consistent schedule and statistics files."""
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "config.json").read_text())
    schedule = tmp_path / "schedule.json"
    stats = tmp_path / "stats.json"
    config["output"] = {"schedule_file": str(schedule), "stats_file": str(stats)}
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps(config))
    subprocess.run([sys.executable, str(root / "main.py"), "-c", str(cfg), *options], check=True)
    result = json.loads(schedule.read_text())
    summary = json.loads(stats.read_text())["summary"]
    assert summary["scheduled_packets"] == result["num_scheduled"] == len(result["schedule"])
    assert summary["total_packets"] == result["num_scheduled"] + result["num_dropped"]


def test_checkpoint_respects_seed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Resume matching trials, and recompute stale or legacy data at a bare path."""
    monkeypatch.chdir(tmp_path)
    path = Path("results.json")
    original = run_simulations([6], 1, 1, 1, str(path))
    assert original == run_simulations([6], 1, 1, 1, str(path))
    updated = run_simulations([6], 1, 1, 2, str(path))
    fresh = run_simulations([6], 1, 1, 2, None)
    key = "2-Approximation"
    assert updated["results"]["6"]["algorithms"][key]["makespan"] == fresh["results"]["6"]["algorithms"][key]["makespan"]
    assert set(updated["results"]["6"]["algorithms"]) == {key}
    assert json.loads(path.read_text()) == updated
    legacy = json.loads(path.read_text())
    del legacy["study"]
    legacy["results"]["6"]["algorithms"][key]["makespan"]["mean"] = -1
    path.write_text(json.dumps(legacy))
    rebuilt = run_simulations([6], 1, 1, 2, str(path))
    assert rebuilt["results"]["6"]["algorithms"][key]["makespan"] == fresh["results"]["6"]["algorithms"][key]["makespan"]


def test_failed_checkpoint_preserves_previous_file(tmp_path: Path) -> None:
    """A write failure preserves the last complete checkpoint."""
    path = tmp_path / "results.json"
    _write_checkpoint(path, {"trial": 1})
    with pytest.raises(TypeError, match="JSON serializable"):
        _write_checkpoint(path, {"trial": object()})
    assert json.loads(path.read_text()) == {"trial": 1}
    assert list(tmp_path.iterdir()) == [path]
