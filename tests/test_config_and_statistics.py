"""Regressions for the configuration boundary and channel accounting."""

import json
from pathlib import Path

import pytest

from config_loader import load_config
from data_structures import Machine, ScheduleEntry, ScheduleResult
from packet_generator import create_machines, generate_packets
from stats import compute_stats


def configured(tmp_path, section, **options: object):
    data = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text())
    data[section].update(options)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data))
    return path


def test_exact_ms_and_period_filter(tmp_path):
    path = configured(tmp_path, "network", hypercycle_duration_s=2.002, duty_cycle_limit=None)
    data = json.loads(path.read_text())
    data["traffic"].update(num_end_devices=1, periods_s=[1.001, 1.002])
    data["cyclic_executive"]["minor_cycle_duration_s"] = 1.001
    path.write_text(json.dumps(data))
    cfg = load_config(str(path), cyclic_override=True)
    assert cfg.network.hypercycle_duration_ms == 2002
    assert cfg.cyclic_executive.minor_cycle_duration_ms == 1001
    jobs = generate_packets(cfg, create_machines(cfg))
    assert [p.release_time for p in jobs] == [0, 1001]


@pytest.mark.parametrize(("section", "options"), [
    ("traffic", {"periods_s": [1.0001]}),
    ("energy", {"supply_voltage_v": -3.3}),
    ("energy", {"i_tx_a": float("inf")}),
    ("lora_phy", {"low_data_rate_optimize": "onn"}),
    ("lora_phy", {"crc_enabled": "false"}),
])
def test_invalid_config_is_rejected(tmp_path, section, options):
    with pytest.raises(ValueError, match=r"milliseconds|voltage|i_tx|low_data|boolean"):
        load_config(str(configured(tmp_path, section, **options)))


def test_output_alias_preserves_file(tmp_path):
    output = tmp_path / "existing.json"
    output.write_text("keep")
    alias = tmp_path / "alias.json"
    alias.symlink_to(output)
    cfg = configured(tmp_path, "output", schedule_file=str(output), stats_file=str(alias))
    with pytest.raises(ValueError, match="distinct output"):
        load_config(str(cfg))
    assert output.read_text() == "keep"


def test_cyclic_flag_validates_effective_config(tmp_path):
    cfg = configured(tmp_path, "cyclic_executive", minor_cycle_duration_s=0)
    with pytest.raises(ValueError, match="positive minor"):
        load_config(str(cfg), cyclic_override=True)


def test_channel_busy_time_is_union():
    machines = [Machine(0, 7, 0), Machine(1, 8, 0)]
    entries = [
        ScheduleEntry(0, 0, 0, 70, 100, deadline_met=True, sf=7, channel=0, release_time=0),
        ScheduleEntry(1, 1, 20, 90, 100, deadline_met=True, sf=8, channel=0, release_time=0),
    ]
    channel = compute_stats(ScheduleResult(entries=entries), [], machines, [], 100, 2)["per_channel"][0]
    assert channel["total_airtime_ms"] == 140
    assert channel["busy_time_ms"] == 90
    assert channel["utilisation_pct"] == 90
    assert channel["receiver_work_pct"] == 140
