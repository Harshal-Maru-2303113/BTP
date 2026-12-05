"""Repeat the TDMA interference sweep on matched 100-node workloads."""

import csv
from collections.abc import Iterator
from pathlib import Path
from statistics import median

import matplotlib.pyplot as plt

from benchmark_professor_nodes import FRAMES, SEEDS
from professor_baseline import generate_streams, simulate_frames

FAULT_RATIOS = (0, 0.1, 0.2, 0.4)


def run_seed(seed: int) -> Iterator[dict[str, int | float | None]]:
    """Yield matched delivery and energy measurements for each fault ratio."""
    streams = generate_streams(100, seed, 0)
    baseline = None
    for alpha in FAULT_RATIOS:
        result = simulate_frames(streams, 2, 8, FRAMES, alpha, seed, 5)
        timeline = [
            (e["node"], e["release_s"], e["start_s"], e["end_s"], e["channel"], e["sf"])
            for e in result["schedule"]
        ]
        if baseline is None:
            baseline = timeline
        if timeline != baseline:
            msg = "Interference sweep changed the initial transmission timeline"
            raise ValueError(msg)
        if result["realized_alpha"] != alpha:
            msg = "Realized interference differs from the requested ratio"
            raise ValueError(msg)
        released = result["released"]
        first = result["first_attempt_delivered"]
        failed = result["first_attempt_failed"]
        recovered = result["retry_delivered"]
        delivered = result["delivered"]
        if first + failed != result["scheduled"]:
            msg = "First-attempt outcomes do not match scheduled traffic"
            raise ValueError(msg)
        if delivered != first + recovered:
            msg = "Delivery count differs from successful attempts"
            raise ValueError(msg)
        expected = (
            delivered + failed - recovered
            + result["missed"] + result["pending_at_end"]
        )
        if released != expected:
            msg = "Packet outcomes do not balance"
            raise ValueError(msg)
        yield {
            "seed": seed,
            "alpha": alpha,
            "frames": FRAMES,
            "nodes": 100,
            "receivers": 8,
            "rho": 0,
            "ack_s": 2,
            "retry_s": 5,
            "interference_slots": result["interference_slots"],
            "released": released,
            "scheduled": result["scheduled"],
            "first_delivered": first,
            "first_failed": failed,
            "retry_delivered": recovered,
            "delivered": delivered,
            "unrecovered": failed - recovered,
            "expired": result["missed"],
            "pending": result["pending_at_end"],
            "first_pct": 100 * first / released,
            "delivered_pct": 100 * delivered / released,
            "recovered_pct": 100 * recovered / failed if failed else None,
            "energy_j": result["radio_energy"]["total_j"],
            "j_per_delivered": result["radio_energy"]["joules_per_delivered"],
        }


def main() -> None:
    """Write the fault sweep and plot delivery across seeds."""
    rows = [row for seed in SEEDS for row in run_seed(seed)]
    out = Path("output")
    out.mkdir(exist_ok=True)
    with (out / "professor_fault_sweep.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

    fig, ax = plt.subplots(figsize=(7, 4), constrained_layout=True)
    ratios = [100 * a for a in FAULT_RATIOS]
    for metric, label in (
        ("first_pct", "First attempt"),
        ("delivered_pct", "After retry window"),
    ):
        groups = [
            [row[metric] for row in rows if row["alpha"] == alpha]
            for alpha in FAULT_RATIOS
        ]
        (line,) = ax.plot(ratios, list(map(median, groups)), marker="o", label=label)
        ax.fill_between(
            ratios,
            list(map(min, groups)),
            list(map(max, groups)),
            color=line.get_color(),
            alpha=0.14,
        )
    ax.set(
        xlabel="TDMA seconds affected by interference (%)",
        ylabel="Delivered / released (%)",
        xticks=ratios,
        title="100 nodes · 5 s retry window · median and range across five seeds",
    )
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.savefig(out / "professor_fault_sweep.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
