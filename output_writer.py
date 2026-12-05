"""Structured JSON output writer.

Writes the full schedule and statistics to separate JSON files.
"""

import json
from pathlib import Path
from typing import Any

from data_structures import CyclicScheduleResult, ScheduleResult


def write_schedule(result: ScheduleResult, path: str) -> None:
    """Write the complete schedule to a JSON file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    data = {
        "feasible": result.feasible,
        "makespan_ms": result.makespan_ms,
        "machine_makespan_ms": result.machine_makespan_ms,
        "approx_w_star": result.approx_ratio_w,
        "num_scheduled": len(result.entries),
        "num_dropped": len(result.dropped_packet_ids),
        "energy_stats": result.energy_stats,
        "schedule": [
            {
                "packet_id": e.packet_id,
                "machine_id": e.machine_id,
                "sf": e.sf,
                "channel": e.channel,
                "release_time_ms": e.release_time,
                "start_time_ms": e.start_time,
                "finish_time_ms": e.finish_time,
                "deadline_ms": e.deadline,
                "deadline_met": e.deadline_met,
            }
            for e in sorted(result.entries, key=lambda e: (e.machine_id, e.start_time))
        ],
        "dropped_packet_ids": result.dropped_packet_ids,
    }

    if isinstance(result, CyclicScheduleResult):
        data["peak_frame_machine_load_ms"] = result.peak_frame_machine_load_ms

    with target.open("w") as f:
        json.dump(data, f, indent=2)

    print(f"  Schedule written to {path}")


def write_stats(stats: dict[str, Any], path: str) -> None:
    """Write simulation statistics to a JSON file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    with target.open("w") as f:
        json.dump(stats, f, indent=2, default=str)

    print(f"  Stats written to {path}")
