"""Reproduce the paired 100-node radio-energy study from the repository root."""

import argparse
import csv
from pathlib import Path
from statistics import median

import matplotlib.pyplot as plt

from benchmark_professor_nodes import SEEDS
from professor_baseline import generate_streams, simulate_frames


def write_paired_comparison(rows: list[dict], path: Path) -> float:
    """Report the within-seed change from no ACK/retries to the 5 s retry configuration."""
    pairs = {}
    for row in rows:
        seed, window = int(row["seed"]), int(row["retry_s"])
        if window in (0, 5):
            if (seed, window) in pairs:
                raise ValueError("Duplicate seed and window in paired energy study")
            pairs[seed, window] = row
    if set(pairs) != {(s, w) for s in SEEDS for w in (0, 5)}:
        raise ValueError("Incomplete paired study")
    comparisons = []
    for seed in SEEDS:
        control, retry = pairs[seed, 0], pairs[seed, 5]
        if int(control["released"]) != int(retry["released"]):
            raise ValueError("Paired seeds have different release counts")
        before, after = float(control["j_per_delivered"]), float(retry["j_per_delivered"])
        comparisons.append(
            dict(
                seed=seed,
                j_per_delivery_0s=before,
                j_per_delivery_5s=after,
                change_j_per_delivery=after - before,
                change_delivery_pp=float(retry["delivery_pct"]) - float(control["delivery_pct"]),
            ),
        )
    with path.open("w", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=comparisons[0])
        writer.writeheader()
        writer.writerows(comparisons)
    return median(r["change_j_per_delivery"] for r in comparisons)


def main() -> None:
    """Measure energy across retry window lengths."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--summarize-existing", action="store_true", help="Use the saved raw sweep for the paired comparison",
    )
    args = parser.parse_args()
    out = Path("output")
    paired_path = out / "professor_retry_energy_paired.csv"
    if args.summarize_existing:
        with (out / "professor_retry_energy.csv").open(newline="") as source:
            write_paired_comparison(list(csv.DictReader(source)), paired_path)
        return
    rows = []
    windows = (0, 5, 10, 15)
    for seed in SEEDS:
        streams = generate_streams(100, seed, 0)
        for window in windows:
            r = simulate_frames(streams, 2 if window else 0, 8, 100, 0.2, seed, window)
            energy = r["radio_energy"]
            rows.append(
                dict(
                    seed=seed,
                    retry_s=window,
                    released=r["released"],
                    delivered=r["delivered"],
                    pending=r["pending_at_end"],
                    retry_delivered=r["retry_delivered"],
                    delivery_pct=100 * r["delivered"] / r["released"],
                    energy_j=energy["total_j"],
                    j_per_delivered=energy["joules_per_delivered"],
                    **energy["state_joules"],
                ),
            )
    out.mkdir(exist_ok=True)
    with (out / "professor_retry_energy.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

    write_paired_comparison(rows, paired_path)
    fig, axes = plt.subplots(1, 2, figsize=(8, 4), constrained_layout=True)
    for seed in sorted({r["seed"] for r in rows}):
        sample = [r for r in rows if r["seed"] == seed]
        for ax, metric in zip(axes, ("delivery_pct", "j_per_delivered"), strict=True):
            ax.plot(windows, [r[metric] for r in sample], marker="o", label=str(seed))
    for ax, label in zip(
        axes,
        ("On-time deliveries / releases (%)", "Radio energy per delivery (J)"),
        strict=True,
    ):
        ax.set_xticks(windows)
        ax.set_xlabel("Retry window (s)")
        ax.set_ylabel(label)
        ax.grid(axis="y", alpha=0.25)
    axes[0].legend(title="Seed", fontsize=8)
    fig.suptitle("100 nodes · 100 frames · 20% TDMA interference")
    fig.savefig(out / "professor_retry_energy.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
