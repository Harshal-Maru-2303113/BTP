"""Compare gateway receiver counts with identical traffic and TDMA faults per seed."""

import csv
from pathlib import Path
from statistics import median

import matplotlib.pyplot as plt

from benchmark_professor_nodes import SEEDS, run_case

RECEIVER_LIMITS = (1, 2, 4, 8)


def main() -> None:
    """Plot delivery and occupancy across receiver counts."""
    rows = [
        run_case((100, seed), receivers=limit)
        for seed in SEEDS
        for limit in RECEIVER_LIMITS
    ]
    output = Path("output")
    output.mkdir(exist_ok=True)
    with (output / "professor_concurrency.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    fig, axes = plt.subplots(2, 2, figsize=(8, 6), constrained_layout=True)
    for ax, (key, label) in zip(
        axes.flat,
        (
            ("unscheduled_expired", "Packets expired before first attempt"),
            ("delivery_pct", "Delivered / released (%)"),
            ("occupied_pct", "Occupied TDMA seconds (%)"),
            ("j_per_delivered", "Device radio energy per delivery (J)"),
        ),
        strict=True,
    ):
        groups = [
            [r[key] for r in rows if r["receivers"] == limit]
            for limit in RECEIVER_LIMITS
        ]
        ax.fill_between(
            RECEIVER_LIMITS, list(map(min, groups)), list(map(max, groups)), alpha=0.2,
        )
        ax.plot(RECEIVER_LIMITS, list(map(median, groups)), marker="o")
        ax.set(
            xlabel="Concurrent gateway receptions",
            ylabel=label,
            xticks=RECEIVER_LIMITS,
        )
        ax.grid(axis="y", alpha=0.25)
    fig.suptitle(
        "100 nodes · 20% TDMA interference · median and range across five seeds",
    )
    fig.savefig(output / "professor_concurrency.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
