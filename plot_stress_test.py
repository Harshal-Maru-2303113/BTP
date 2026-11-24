#!/usr/bin/env python3
"""Plot adversarial worst-case benchmark results.

Plots each algorithm's makespan divided by a proven lower bound on OPT, on the
suites built to stress the heuristics. Ratios are upper bounds on ratio to OPT.
"""

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

plt.rcParams.update(
    {
        "font.family": "serif",
        "font.size": 11,
        "axes.titlesize": 13,
        "axes.labelsize": 12,
        "figure.dpi": 300,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
    },
)


def main() -> None:
    """Generate the benchmark figures."""
    json_path = "output/stress_test_results.json"
    if not Path(json_path).exists():
        print(f"Error: {json_path} does not exist.")
        return

    with Path(json_path).open() as f:
        data = json.load(f)

    # 1. Plot Suite 3: Min-Min Bottleneck Contention
    suite3 = data["suite_3_min_min_starvation"]
    labels3 = [f"m={inst['m']}\n(n={inst['n']})" for inst in suite3]

    ratios_2a_3 = [inst["2_approx"]["ratio_to_lb"] for inst in suite3]
    ratios_mm_3 = [inst["baselines"]["Min-Min"]["ratio_to_lb"] for inst in suite3]
    ratios_gr_3 = [
        inst["baselines"]["Greedy Least-Loaded"]["ratio_to_lb"] for inst in suite3
    ]
    ratios_mx_3 = [inst["baselines"]["Max-Min"]["ratio_to_lb"] for inst in suite3]

    x = np.arange(len(labels3))
    width = 0.2

    _fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.bar(
        x - 1.5 * width,
        ratios_2a_3,
        width,
        label="2-Approx (Ours)",
        color="#1f77b4",
        edgecolor="black",
    )
    ax.bar(
        x - 0.5 * width,
        ratios_mm_3,
        width,
        label="Min-Min",
        color="#ff7f0e",
        edgecolor="black",
    )
    ax.bar(
        x + 0.5 * width,
        ratios_gr_3,
        width,
        label="Greedy Least-Loaded",
        color="#2ca02c",
        edgecolor="black",
    )
    ax.bar(
        x + 1.5 * width,
        ratios_mx_3,
        width,
        label="Max-Min",
        color="#9467bd",
        edgecolor="black",
    )

    ax.axhline(
        2.0,
        color="red",
        linestyle="--",
        linewidth=1.8,
        label="2-Approx guarantee (2.0 × OPT)",
    )

    ax.set_ylabel("Makespan / proven lower bound on OPT")
    ax.set_title("Suite 3: Min-Min Bottleneck Contention")
    ax.set_xticks(x)
    ax.set_xticklabels(labels3)
    ax.grid(axis="y", linestyle="--", alpha=0.6)
    ax.legend(frameon=True, facecolor="white", framealpha=0.9, loc="upper left")
    plt.tight_layout()
    plt.savefig("output/adversarial_min_min_failure.png")
    plt.close()
    print("Saved output/adversarial_min_min_failure.png")

    # 2. Plot Suite 5: Unrelated Machines Adversary
    suite5 = data["suite_5_unrelated_adversarial"]
    labels5 = [f"m={inst['m']}\n(n={inst['n']})" for inst in suite5]

    ratios_2a_5 = [inst["2_approx"]["ratio_to_lb"] for inst in suite5]
    ratios_mm_5 = [inst["baselines"]["Min-Min"]["ratio_to_lb"] for inst in suite5]
    ratios_gr_5 = [
        inst["baselines"]["Greedy Least-Loaded"]["ratio_to_lb"] for inst in suite5
    ]
    ratios_mx_5 = [inst["baselines"]["Max-Min"]["ratio_to_lb"] for inst in suite5]

    x5 = np.arange(len(labels5))
    _fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.bar(
        x5 - 1.5 * width,
        ratios_2a_5,
        width,
        label="2-Approx (Ours)",
        color="#1f77b4",
        edgecolor="black",
    )
    ax.bar(
        x5 - 0.5 * width,
        ratios_mm_5,
        width,
        label="Min-Min",
        color="#ff7f0e",
        edgecolor="black",
    )
    ax.bar(
        x5 + 0.5 * width,
        ratios_gr_5,
        width,
        label="Greedy Least-Loaded",
        color="#2ca02c",
        edgecolor="black",
    )
    ax.bar(
        x5 + 1.5 * width,
        ratios_mx_5,
        width,
        label="Max-Min",
        color="#9467bd",
        edgecolor="black",
    )

    ax.axhline(
        2.0,
        color="red",
        linestyle="--",
        linewidth=1.8,
        label="2-Approx guarantee (2.0 × OPT)",
    )

    ax.set_ylabel("Makespan / proven lower bound on OPT")
    ax.set_title("Suite 5: Unrelated Machine Contention")
    ax.set_xticks(x5)
    ax.set_xticklabels(labels5)
    ax.grid(axis="y", linestyle="--", alpha=0.6)
    ax.legend(frameon=True, facecolor="white", framealpha=0.9, loc="upper left")
    plt.tight_layout()
    plt.savefig("output/adversarial_unrelated_failure.png")
    plt.close()
    print("Saved output/adversarial_unrelated_failure.png")


if __name__ == "__main__":
    main()
