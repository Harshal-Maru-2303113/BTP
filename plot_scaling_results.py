#!/usr/bin/env python3
"""Plot large-scale scheduling simulation results.

Reads output/large_scale_simulation.json and generates high-resolution,
publication-quality figures:
  1. output/makespan_scaling.png       — All 5 algorithms
  2. output/makespan_zoom_scaling.png  — 4 high-performance algorithms
  3. output/ratio_scaling.png          — Ratio to a proven lower bound on OPT
  4. output/runtime_scaling.png        — Execution time scaling (log-log)
  5. output/simulation_dashboard.png   — Comprehensive 2x2 dashboard
"""

import argparse
import json
from pathlib import Path
from typing import TypedDict

import matplotlib.pyplot as plt
import numpy as np

# Configure clean aesthetic matplotlib styling
plt.rcParams.update(
    {
        "font.family": "serif",
        "font.size": 11,
        "axes.titlesize": 13,
        "axes.labelsize": 12,
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "legend.fontsize": 10,
        "figure.titlesize": 14,
        "figure.dpi": 300,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
    },
)

ALGO_COLORS = {
    "2-Approximation": "#1f77b4",  # Solid Blue
    "Greedy Least-Loaded": "#2ca02c",  # Forest Green
    "Min-Min": "#ff7f0e",  # Bright Orange
    "Max-Min": "#9467bd",  # Royal Purple
    "Random Assignment": "#d62728",  # Crimson Red
}

ALGO_MARKERS = {
    "2-Approximation": "o",
    "Greedy Least-Loaded": "s",
    "Min-Min": "^",
    "Max-Min": "D",
    "Random Assignment": "x",
}

ALGO_LINESTYLES = {
    "2-Approximation": "-",
    "Greedy Least-Loaded": "--",
    "Min-Min": "-.",
    "Max-Min": ":",
    "Random Assignment": "--",
}


class TrialSummary(TypedDict):
    """Summary statistics for one packet count."""

    algorithms: dict[str, dict[str, dict[str, float]]]


class SimulationData(TypedDict):
    """Scaling measurements grouped by packet count."""

    n_values: list[int]
    num_runs: int
    results: dict[str, TrialSummary]


def load_data(json_path: str | Path) -> SimulationData:
    """Read aggregated scaling measurements."""
    with Path(json_path).open() as f:
        return json.load(f)


def plot_all_makespans(data: SimulationData, out_dir: str | Path) -> None:
    """Plot 1: Makespan vs n for all 5 algorithms with error bands."""
    n_vals = [int(n) for n in data["n_values"]]
    _fig, ax = plt.subplots(figsize=(8.5, 5.5))

    for algo, color in ALGO_COLORS.items():
        means = []
        stds = []
        for n_str in [str(n) for n in n_vals]:
            stats = data["results"][n_str]["algorithms"][algo]["makespan"]
            means.append(stats["mean"] / 1000.0)  # convert ms to seconds
            stds.append(stats["std"] / 1000.0)

        means = np.array(means)
        stds = np.array(stds)

        ax.plot(
            n_vals,
            means,
            label=algo,
            color=color,
            marker=ALGO_MARKERS[algo],
            linestyle=ALGO_LINESTYLES[algo],
            linewidth=2,
            markersize=6,
        )
        ax.fill_between(n_vals, means - stds, means + stds, color=color, alpha=0.15)

    ax.set_xlabel("Number of Packets ($n$)")
    ax.set_ylabel("Average Makespan $C_{\\max}$ (seconds)")
    ax.set_title(
        f"Makespan Scaling: $n = {n_vals[0]}$ to ${n_vals[-1]:,}$ ({data['num_runs']} Trials per $n$)",
    )
    ax.grid(visible=True, linestyle="--", alpha=0.6)
    ax.legend(frameon=True, facecolor="white", framealpha=0.9)
    plt.tight_layout()
    path = Path(out_dir) / "makespan_scaling.png"
    plt.savefig(path)
    plt.close()
    print(f"Saved: {path}")


def plot_zoomed_makespans(data: SimulationData, out_dir: str | Path) -> None:
    """Plot 2: Makespan vs n comparing the 4 coordinated algorithms."""
    n_vals = [int(n) for n in data["n_values"]]
    _fig, ax = plt.subplots(figsize=(8.5, 5.5))

    algos = ["2-Approximation", "Greedy Least-Loaded", "Min-Min", "Max-Min"]

    for algo in algos:
        color = ALGO_COLORS[algo]
        means = []
        stds = []
        for n_str in [str(n) for n in n_vals]:
            stats = data["results"][n_str]["algorithms"][algo]["makespan"]
            means.append(stats["mean"] / 1000.0)  # seconds
            stds.append(stats["std"] / 1000.0)

        means = np.array(means)
        stds = np.array(stds)

        ax.plot(
            n_vals,
            means,
            label=algo,
            color=color,
            marker=ALGO_MARKERS[algo],
            linestyle=ALGO_LINESTYLES[algo],
            linewidth=2,
            markersize=6,
        )
        ax.fill_between(n_vals, means - stds, means + stds, color=color, alpha=0.15)

    ax.set_xlabel("Number of Packets ($n$)")
    ax.set_ylabel("Average Makespan $C_{\\max}$ (seconds)")
    ax.set_title(
        f"Makespan Comparison (Coordinated Algorithms): $n = {n_vals[0]}$ to ${n_vals[-1]:,}$",
    )
    ax.grid(visible=True, linestyle="--", alpha=0.6)
    ax.legend(frameon=True, facecolor="white", framealpha=0.9)
    plt.tight_layout()
    path = Path(out_dir) / "makespan_zoom_scaling.png"
    plt.savefig(path)
    plt.close()
    print(f"Saved: {path}")


def plot_empirical_ratios(data: SimulationData, out_dir: str | Path) -> None:
    """Plot 3: Ratio to a proven lower bound on OPT, with the 2.0 guarantee line."""
    n_vals = [int(n) for n in data["n_values"]]
    _fig, ax = plt.subplots(figsize=(8.5, 5.5))

    for algo, color in ALGO_COLORS.items():
        if algo == "Random Assignment":
            continue  # Random ratio is ~15-20, plot on inset or skip to keep graph focused
        means = []
        stds = []
        for n_str in [str(n) for n in n_vals]:
            stats = data["results"][n_str]["algorithms"][algo]["ratio"]
            means.append(stats["mean"])
            stds.append(stats["std"])

        means = np.array(means)
        stds = np.array(stds)

        ax.plot(
            n_vals,
            means,
            label=algo,
            color=color,
            marker=ALGO_MARKERS[algo],
            linestyle=ALGO_LINESTYLES[algo],
            linewidth=2,
            markersize=6,
        )
        ax.fill_between(n_vals, means - stds, means + stds, color=color, alpha=0.15)

    # Theoretical bound line
    ax.axhline(
        2.0,
        color="black",
        linestyle=":",
        linewidth=2,
        label="2-Approx guarantee ($2.0 \\times$ OPT)",
    )

    ax.set_xlabel("Number of Packets ($n$)")
    ax.set_ylabel("Makespan / lower bound on OPT")
    ax.set_title("Ratio to a Proven Lower Bound on OPT")
    ax.grid(visible=True, linestyle="--", alpha=0.6)
    ax.legend(frameon=True, facecolor="white", framealpha=0.9, loc="center right")
    plt.tight_layout()
    path = Path(out_dir) / "ratio_scaling.png"
    plt.savefig(path)
    plt.close()
    print(f"Saved: {path}")


def plot_runtimes(data: SimulationData, out_dir: str | Path) -> None:
    """Plot 4: Execution time vs n on log-log scale."""
    n_vals = [int(n) for n in data["n_values"]]
    _fig, ax = plt.subplots(figsize=(8.5, 5.5))

    for algo, color in ALGO_COLORS.items():
        means = []
        for n_str in [str(n) for n in n_vals]:
            stats = data["results"][n_str]["algorithms"][algo]["runtime"]
            means.append(max(stats["mean"], 1e-4))

        ax.plot(
            n_vals,
            means,
            label=algo,
            color=color,
            marker=ALGO_MARKERS[algo],
            linestyle=ALGO_LINESTYLES[algo],
            linewidth=2,
            markersize=6,
        )

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Number of Packets ($n$, log scale)")
    ax.set_ylabel("Average Execution Time (seconds, log scale)")
    ax.set_title(
        f"Runtime Scaling: $n = {n_vals[0]}$ to ${n_vals[-1]:,}$ (Log-Log Scale)",
    )
    ax.grid(visible=True, which="both", linestyle="--", alpha=0.5)
    ax.legend(frameon=True, facecolor="white", framealpha=0.9)
    plt.tight_layout()
    path = Path(out_dir) / "runtime_scaling.png"
    plt.savefig(path)
    plt.close()
    print(f"Saved: {path}")


def plot_dashboard(data: SimulationData, out_dir: str | Path) -> None:
    """Plot 5: 2x2 comprehensive publication dashboard."""
    n_vals = [int(n) for n in data["n_values"]]
    _fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(15, 11))

    # Panel (a): All Makespans
    for algo, color in ALGO_COLORS.items():
        means = [
            data["results"][str(n)]["algorithms"][algo]["makespan"]["mean"] / 1000.0
            for n in n_vals
        ]
        ax1.plot(
            n_vals,
            means,
            label=algo,
            color=color,
            marker=ALGO_MARKERS[algo],
            linewidth=1.8,
            markersize=5,
        )
    ax1.set_title("(a) Overall Makespan ($C_{\\max}$ in seconds)")
    ax1.set_xlabel("Number of Packets ($n$)")
    ax1.set_ylabel("Makespan (s)")
    ax1.grid(visible=True, linestyle="--", alpha=0.5)
    ax1.legend(fontsize=8, loc="upper left")

    # Panel (b): Zoomed Makespan
    for algo in ["2-Approximation", "Greedy Least-Loaded", "Min-Min", "Max-Min"]:
        means = [
            data["results"][str(n)]["algorithms"][algo]["makespan"]["mean"] / 1000.0
            for n in n_vals
        ]
        ax2.plot(
            n_vals,
            means,
            label=algo,
            color=ALGO_COLORS[algo],
            marker=ALGO_MARKERS[algo],
            linewidth=1.8,
            markersize=5,
        )
    ax2.set_title("(b) Coordinated Schedulers Detail")
    ax2.set_xlabel("Number of Packets ($n$)")
    ax2.set_ylabel("Makespan (s)")
    ax2.grid(visible=True, linestyle="--", alpha=0.5)
    ax2.legend(fontsize=8, loc="upper left")

    # Panel (c): Approximation Ratio
    for algo in ["2-Approximation", "Greedy Least-Loaded", "Min-Min", "Max-Min"]:
        means = [
            data["results"][str(n)]["algorithms"][algo]["ratio"]["mean"] for n in n_vals
        ]
        ax3.plot(
            n_vals,
            means,
            label=algo,
            color=ALGO_COLORS[algo],
            marker=ALGO_MARKERS[algo],
            linewidth=1.8,
            markersize=5,
        )
    ax3.axhline(
        2.0, color="black", linestyle=":", linewidth=2, label="2-Approx guarantee (2.0)",
    )
    ax3.set_title("(c) Ratio to Proven Lower Bound on OPT")
    ax3.set_xlabel("Number of Packets ($n$)")
    ax3.set_ylabel("Makespan / lower bound")
    ax3.grid(visible=True, linestyle="--", alpha=0.5)
    ax3.legend(fontsize=8, loc="lower right")

    # Panel (d): Runtime
    for algo, color in ALGO_COLORS.items():
        means = [
            max(data["results"][str(n)]["algorithms"][algo]["runtime"]["mean"], 1e-4)
            for n in n_vals
        ]
        ax4.plot(
            n_vals,
            means,
            label=algo,
            color=color,
            marker=ALGO_MARKERS[algo],
            linewidth=1.8,
            markersize=5,
        )
    ax4.set_xscale("log")
    ax4.set_yscale("log")
    ax4.set_title("(d) Execution Time Scaling (Log-Log)")
    ax4.set_xlabel("Number of Packets ($n$)")
    ax4.set_ylabel("Execution Time (s)")
    ax4.grid(visible=True, which="both", linestyle="--", alpha=0.5)
    ax4.legend(fontsize=8, loc="upper left")

    plt.suptitle(
        f"Large-Scale LoRaWAN Scheduling Performance Evaluation ($n = {n_vals[0]}$ to ${n_vals[-1]:,}$)",
        fontsize=16,
        y=0.99,
    )
    plt.tight_layout()
    path = Path(out_dir) / "simulation_dashboard.png"
    plt.savefig(path)
    plt.close()
    print(f"Saved: {path}")


def main() -> None:
    """Generate the benchmark figures."""
    parser = argparse.ArgumentParser(description="Plot Simulation Results")
    parser.add_argument("--json", "-j", default="output/large_scale_simulation.json")
    parser.add_argument("--outdir", "-o", default="output")
    args = parser.parse_args()

    if not Path(args.json).exists():
        print(f"Error: {args.json} does not exist. Run simulate_scaling.py first.")
        return

    Path(args.outdir).mkdir(parents=True, exist_ok=True)
    data = load_data(args.json)

    plot_all_makespans(data, args.outdir)
    plot_zoomed_makespans(data, args.outdir)
    plot_empirical_ratios(data, args.outdir)
    plot_runtimes(data, args.outdir)
    plot_dashboard(data, args.outdir)
    print("\nAll plots successfully generated in:", args.outdir)


if __name__ == "__main__":
    main()
