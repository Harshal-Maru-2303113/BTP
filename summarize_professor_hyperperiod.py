"""Summarize finished runs by period profile and offered load."""

import csv
from itertools import product
from pathlib import Path
from statistics import median

import matplotlib.pyplot as plt

from benchmark_professor_nodes import SEEDS
from summarize_professor_utilization import BANDS


def main() -> None:
    """Aggregate full-hyperperiod results into utilization bands."""
    out = Path("output")
    with (out / "professor_hyperperiod.csv").open(newline="") as file:
        rows = list(csv.DictReader(file))
    expected = set(product(("full_grid",), (100, 250, 500, 750, 1000), SEEDS))
    expected.update(product(("unrestricted",), (750, 1000), SEEDS))
    if (
        len(rows) != len(expected)
        or {(r["profile"], int(r["nodes"]), int(r["seed"])) for r in rows} != expected
    ):
        msg = "Incomplete or duplicated study cases"
        raise ValueError(msg)
    summary = []
    for profile in ("full_grid", "unrestricted"):
        for band in BANDS:
            group = [r for r in rows if r["profile"] == profile and r["band"] == band]
            if not group:
                continue
            clear = sum(int(r["expired"]) == 0 for r in group)
            row = {
                "profile": profile,
                "band": band,
                "cases": len(group),
                "cases_without_expired": clear,
                "pct_without_expired": 100 * clear / len(group),
                "all_delivered_cases": sum(
                    r["released"] == r["delivered"] for r in group
                ),
            }
            for key in (
                "offered_pct",
                "occupancy_pct",
                "delivered_pct",
                "energy_j",
                "j_per_delivered",
            ):
                row["median_" + key] = median(float(r[key]) for r in group)
            summary.append(row)
    with (out / "professor_hyperperiod_bands.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=summary[0])
        writer.writeheader()
        writer.writerows(summary)
    fig, axes = plt.subplots(2, 2, figsize=(9, 7), constrained_layout=True)
    for ax, (metric, ylabel) in zip(
        axes.flat,
        (
            ("offered_pct", "Offered utilization (%)"),
            ("occupancy_pct", "TDMA occupancy (%)"),
            ("delivered_pct", "Delivered by deadline (%)"),
            ("j_per_delivered", "Device radio energy per delivery (J)"),
        ),
        strict=True,
    ):
        for profile, label in (
            ("full_grid", "Full hyperperiod"),
            ("unrestricted", "Unrestricted periods · 100 frames"),
        ):
            subset = [r for r in rows if r["profile"] == profile]
            nodes = sorted({int(r["nodes"]) for r in subset})
            groups = [
                [float(r[metric]) for r in subset if int(r["nodes"]) == n]
                for n in nodes
            ]
            ax.plot(nodes, list(map(median, groups)), marker="o", label=label)
            ax.fill_between(
                nodes, list(map(min, groups)), list(map(max, groups)), alpha=0.15,
            )
        ax.set(xlabel="Nodes", ylabel=ylabel, xticks=[100, 250, 500, 750, 1000])
        ax.grid(axis="y", alpha=0.25)
    axes[0, 0].legend(fontsize=8)
    fig.suptitle("20% TDMA interference · median and range over five seeds")
    fig.savefig(out / "professor_hyperperiod.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
