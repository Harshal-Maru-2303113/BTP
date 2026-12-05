#!/usr/bin/env python3
"""Compare the cyclic scheduler and four deadline heuristics on one workload."""

import argparse
import json
import time
from pathlib import Path

from baselines import DEADLINE_CONSTRAINED_BASELINES
from config_loader import load_config
from lorawan_energy import compute_energy_matrix
from lorawan_toa import compute_toa_matrix
from packet_generator import create_machines, generate_packets
from scheduler.cyclic_hypercycle_wrapper import run_cyclic_hypercycle_scheduler
from validator.invariant_checker import check_schedule_validity


def main() -> None:
    """Print the comparison and save the same metrics for each scheduler."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", "-c", default="config.json")
    args = parser.parse_args()

    config = load_config(args.config)
    machines = create_machines(config)
    packets = generate_packets(config, machines)
    horizon = config.network.hypercycle_duration_ms
    airtimes = compute_toa_matrix(packets, machines, config)
    energies = compute_energy_matrix(packets, machines, config, airtimes)

    started = time.perf_counter()
    cyclic = run_cyclic_hypercycle_scheduler(
        packets, machines, airtimes, config, energies,
        enable_energy_opt=config.energy.enable_energy_optimization,
    )
    schedules = {"Cyclic": (cyclic, time.perf_counter() - started)}
    for name, baseline in DEADLINE_CONSTRAINED_BASELINES.items():
        started = time.perf_counter()
        result = baseline(
            packets, machines, airtimes, horizon,
            max_demod=config.gateway.max_concurrent_demodulations, E_full=energies,
        )
        schedules[name] = (result, time.perf_counter() - started)

    print(f"{len(packets)} packets, {len(machines)} machines, {horizon} ms hypercycle")
    print(f"{'Algorithm':<32} {'Admitted':>8} {'Dropped':>8} {'Last finish (ms)':>16} "
          f"{'Max load (ms)':>14} {'Energy (mJ)':>12} {'Runtime (s)':>12}")
    rows = {}
    for name, (schedule, elapsed) in schedules.items():
        if config.validation.check_invariants:
            check_schedule_validity(
                schedule.entries, machines, horizon, config.gateway.max_concurrent_demodulations,
                packets=packets, P_full=airtimes, dropped_packet_ids=schedule.dropped_packet_ids,
            )
        loads = [0] * len(machines)
        for entry in schedule.entries:
            loads[entry.machine_id] += entry.finish_time - entry.start_time
        max_load = max(loads, default=0)
        admitted = len(schedule.entries)
        dropped = len(schedule.dropped_packet_ids)
        energy = schedule.energy_stats["scheduled_energy_mj"]
        rows[name] = {
            "scheduled_count": admitted,
            "dropped_count": dropped,
            "admission_pct": round(100 * admitted / max(1, len(packets)), 2),
            "makespan_ms": schedule.makespan_ms,
            "machine_makespan_ms": max_load,
            "energy_mj": energy,
            "runtime_s": elapsed,
        }
        print(f"{name:<32} {admitted:>8} {dropped:>8} {schedule.makespan_ms:>16} "
              f"{max_load:>14} {energy:>12.2f} {elapsed:>12.4f}")

    output = {
        "instance": {"n": len(packets), "m": len(machines), "H_ms": horizon},
        "algorithms": rows,
    }
    destination = Path("output/baseline_comparison.json")
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(f"Results saved to {destination}")


if __name__ == "__main__":
    main()
