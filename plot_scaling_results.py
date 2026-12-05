#!/usr/bin/env python3
"""Plot the core assignment scaling measurements in a completed or partial checkpoint."""

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt


def main() -> None:
    """Plot trial means with one population standard deviation for each completed size."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", "-j", type=Path, default=Path("output/large_scale_simulation.json"))
    parser.add_argument("--outdir", "-o", type=Path, default=Path("output"))
    args = parser.parse_args()
    with args.json.open() as file:
        data = json.load(file)
    if data.get("study") != "core-assignment-v1":
        parser.error("Generate a core assignment checkpoint with simulate_scaling.py")
    results = data["results"]
    sizes = sorted(map(int, results))
    if not sizes:
        parser.error("The checkpoint has no completed sizes")
    args.outdir.mkdir(exist_ok=True, parents=True)
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), layout="constrained")
    for axis, (metric, label) in zip(axes, [
        ("makespan", "Maximum machine load (ms)"),
        ("ratio", "Maximum machine load / lower bound"),
        ("runtime", "Assignment runtime (s)"),
    ], strict=True):
        stats = [results[str(n)]["algorithms"]["2-Approximation"][metric] for n in sizes]
        axis.errorbar(sizes, [s["mean"] for s in stats], yerr=[s["std"] for s in stats], marker="o", capsize=3)
        axis.set(xlabel="Packets", ylabel=label)
        axis.grid(axis="y", alpha=0.3)
    trials = data["num_runs"]
    fig.suptitle(f"Core machine-load assignment ({trials} trials per size, mean ± SD)")
    target = args.outdir / "simulation_dashboard.png"
    fig.savefig(target, dpi=180)
    plt.close(fig)
    print(f"Saved {target}")


if __name__ == "__main__":
    main()
