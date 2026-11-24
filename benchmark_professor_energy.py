"""Reproduce the paired 100-node radio-energy study from the repository root."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt

from professor_baseline import generate_streams, simulate_frames


def main() -> None:
    """Measure energy across retry window lengths."""
    rows = []
    windows = (0, 5, 10, 15)
    for seed in (17, 31, 42, 59, 73):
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
    out = Path("output")
    out.mkdir(exist_ok=True)
    with (out / "professor_retry_energy.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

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
