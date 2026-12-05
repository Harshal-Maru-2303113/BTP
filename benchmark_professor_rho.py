"""Paired minimum-SF shifts at the professor's specified 100-node ACK duration."""

import csv
from pathlib import Path
from statistics import mean, median

import matplotlib.pyplot as plt

from benchmark_professor_nodes import SEEDS, run_case
from professor_baseline import generate_streams

SHIFTS = (-1, -0.5, 0, 0.5, 1)


def main() -> None:
    """Summarize the effect of spreading-factor shifts across seeds."""
    rows = []
    for seed in SEEDS:
        base = generate_streams(100, seed, 0)
        for rho in SHIFTS:
            population = generate_streams(100, seed, rho)
            row = run_case((100, seed), rho)
            row.update(
                shifted_nodes=sum(
                    a.minimum_sf != b.minimum_sf
                    for a, b in zip(base, population, strict=True)
                ),
                period_increases=sum(
                    b.period_s > a.period_s
                    for a, b in zip(base, population, strict=True)
                ),
                period_decreases=sum(
                    b.period_s < a.period_s
                    for a, b in zip(base, population, strict=True)
                ),
                mean_min_sf=mean(s.minimum_sf for s in population),
                mean_period_s=mean(s.period_s for s in population),
            )
            rows.append(row)
    output = Path("output")
    output.mkdir(exist_ok=True)
    with (output / "professor_rho_sweep.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    fig, axes = plt.subplots(2, 2, figsize=(8, 6), constrained_layout=True)
    for ax, metric, label in zip(
        axes.flat,
        ("mean_min_sf", "offered_pct", "delivery_pct", "j_per_delivered"),
        (
            "Mean node minimum SF",
            "Offered utilization (%)",
            "Delivered / released (%)",
            "Radio energy per delivery (J)",
        ),
        strict=True,
    ):
        groups = [[r[metric] for r in rows if r["rho"] == rho] for rho in SHIFTS]
        ax.plot(SHIFTS, list(map(median, groups)), marker="o")
        ax.fill_between(
            SHIFTS, list(map(min, groups)), list(map(max, groups)), alpha=0.2,
        )
        ax.set(xlabel="SF shift parameter ρ", ylabel=label, xticks=SHIFTS)
        ax.grid(axis="y", alpha=0.25)
    fig.suptitle("100 nodes · 100 frames · median and range across five seeds")
    fig.savefig(output / "professor_rho_sweep.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
