"""Full-period and unrestricted-period experiments using the existing scheduler."""

import argparse
import csv
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import product
from math import lcm
from multiprocessing import get_context
from pathlib import Path

from benchmark_professor_nodes import SEEDS
from professor_baseline import generate_streams, multicast_ack_seconds, simulate_frames
from summarize_professor_utilization import band_for


def run(case: tuple[str, int, int]) -> dict[str, str | int | float | None]:
    """Simulate one workload profile over its observation horizon."""
    profile, nodes, seed = case
    exact = profile == "full_grid"
    streams = generate_streams(nodes, seed, 0, full_period_grid=exact)
    horizon = lcm(*(s.period_s for s in streams))
    frames = horizon // 100 if exact else 100
    ack = multicast_ack_seconds(nodes)
    r = simulate_frames(streams, ack, 8, frames, 0.2, seed, 5)
    if r["released"] != r["scheduled"] + r["missed"] + r["pending_at_end"]:
        msg = "Released packet counts do not balance"
        raise ValueError(msg)
    if r["scheduled"] != r["delivered"] + r["unrecovered_transmission_losses"]:
        msg = "Scheduled packet counts do not balance"
        raise ValueError(msg)
    if exact:
        if not (r["observation_s"] == horizon and r["pending_at_end"] == 0):
            msg = "Exact observation window ended with unfinished work"
            raise ValueError(msg)
        if r["released"] != sum(horizon // s.period_s for s in streams):
            msg = "Full-hyperperiod release count differs from theoretical demand"
            raise ValueError(msg)
    load = 100 * r["offered_utilization_hyperperiod"]
    return {
        "profile": profile,
        "nodes": nodes,
        "seed": seed,
        "hyperperiod_s": horizon,
        "frames": frames,
        "ack_bytes": (nodes + 7) // 8,
        "ack_s": ack,
        "tdma_s": r["tdma_s"],
        "offered_pct": load,
        "band": band_for(load),
        "released": r["released"],
        "scheduled": r["scheduled"],
        "expired": r["missed"],
        "pending": r["pending_at_end"],
        "first_failed": r["first_attempt_failed"],
        "retry_delivered": r["retry_delivered"],
        "delivered": r["delivered"],
        "fault_slots": r["interference_slots"],
        "occupancy_pct": 100 * r["actual_tdma_utilization"],
        "delivered_pct": 100 * r["delivered"] / r["released"],
        "energy_j": r["radio_energy"]["total_j"],
        "j_per_delivered": r["radio_energy"]["joules_per_delivered"],
    }


def main() -> None:
    """Execute the selected hyperperiod cases and record each completed run."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip completed cases in the existing CSV for this study",
    )
    args = parser.parse_args()
    cases = list(product(("full_grid",), (100, 250, 500, 750, 1000), SEEDS))
    cases.extend(product(("unrestricted",), (750, 1000), SEEDS))
    path = Path("output/professor_hyperperiod.csv")
    fieldnames = None
    if args.resume and path.exists() and path.stat().st_size:
        with path.open(newline="") as file:
            reader = csv.DictReader(file)
            fieldnames = reader.fieldnames
            completed = set()
            for row in reader:
                if not all(row.values()) or None in row:
                    msg = "Incomplete CSV row in existing results"
                    raise ValueError(msg)
                key = (row["profile"], int(row["nodes"]), int(row["seed"]))
                if key not in cases or key in completed:
                    msg = f"Unexpected or duplicate case in existing results: {key}"
                    raise ValueError(msg)
                completed.add(key)
        cases = [case for case in cases if case not in completed]
    if not cases:
        print("All study cases are present.")
        return
    path.parent.mkdir(exist_ok=True)
    with (
        path.open("a" if fieldnames else "w", newline="") as file,
        ProcessPoolExecutor(max_workers=5, mp_context=get_context("fork")) as pool,
    ):
        writer = csv.DictWriter(file, fieldnames=fieldnames) if fieldnames else None
        for future in as_completed([pool.submit(run, case) for case in cases]):
            row = future.result()
            if writer is None:
                writer = csv.DictWriter(file, fieldnames=row)
                writer.writeheader()
            writer.writerow(row)
            file.flush()
            print(row["profile"], row["nodes"], row["seed"], flush=True)


if __name__ == "__main__":
    main()
