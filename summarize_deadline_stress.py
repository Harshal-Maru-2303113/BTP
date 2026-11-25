"""Build the 10,000-packet comparison tables and figure from validated runs."""

import csv
from pathlib import Path
from statistics import median

import matplotlib.pyplot as plt

from benchmark_deadline_stress import NAMES, SCENARIOS, SEEDS

OFFERED_PACKETS = 10_000
DEFAULT_PAIR_FRAME_MS = 100
OUT = Path("output")
TRAFFIC = ("Cyclic", *NAMES)


def read_rows(name: str) -> list[dict[str, str]]:
    """Load the recorded rows for a deadline experiment."""
    with (OUT / f"deadline_{name}_10k.csv").open() as source:
        return list(csv.DictReader(source))


def group(rows: list[dict[str, str]], scenario: str, algo: str, frame: int | None=None) -> list[dict[str, str]]:
    """Select one scheduler and verify its paired seeds."""
    subset = sorted(
        (
            r
            for r in rows
            if r["scenario"] == scenario
            and r["algorithm"] == algo
            and (frame is None or int(r["frame_ms"]) == frame)
        ),
        key=lambda r: int(r["seed"]),
    )
    if tuple(int(r["seed"]) for r in subset) != SEEDS:
        msg = "Missing or duplicate paired seeds"
        raise ValueError(msg)
    return subset


def summarize(rows: list[dict[str, str]]) -> list[str]:
    """Format the median metrics for completed trials."""
    ok = [r for r in rows if r["status"] == "ok"]
    if not (all(int(r["offered"]) == OFFERED_PACKETS for r in rows)):
        msg = "Unexpected offered packet count"
        raise ValueError(msg)
    if not ok:
        return ["—"] * 5
    return [
        f"{median(int(r['scheduled']) for r in ok):,}",
        f"{median(100 * int(r['critical']) / int(r['critical_offered']) for r in ok):.2f}%",
        f"{median(float(r['cpu_s']) for r in ok):.2f}",
        f"{median(float(r['mj_per_scheduled']) for r in ok):.2f}",
        f"{median(int(r['max_machine_load_ms']) for r in ok):,.0f}",
    ]


def frame_data(rows: list[dict[str, str]], sweep: list[dict[str, str]], level: int, frame: int) -> list[dict[str, str]]:
    """Select the matching baseline or frame sweep measurements."""
    s = f"channel_pairs_{level}"
    return (
        group(rows, s, "Cyclic") if frame == DEFAULT_PAIR_FRAME_MS else group(sweep, s, "Cyclic", frame)
    )


def main() -> None:
    """Build the deadline comparison tables and figure."""
    traffic = read_rows("stress")
    pairs = read_rows("channel_pairs")
    sweep = read_rows("frame_sweep")
    extended = read_rows("extended")
    lines = [
        "# Results for 10,000 offered packets",
        "",
        "Each cell summarizes three paired traffic seeds (17, 42 and 73). Values are medians, including the median of per-seed critical admission percentages. Runtime is process CPU seconds for the complete schedule. A dash means no completed schedule within the budget. See the companion study for workload definitions.",
        "",
    ]
    for s in SCENARIOS:
        lines.extend(
            [
                f"## {s.replace('_', ' ').title()}",
                "",
                "| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ],
        )
        cases = [(a, group(traffic, s, a)) for a in TRAFFIC]
        if s == "staggered":
            cases.append(("Cyclic (180 s retry)", group(extended, s, "Cyclic")))
        for name, trials in cases:
            completed = sum(r["status"] == "ok" for r in trials)
            lines.append(
                "| " + " | ".join([name, f"{completed}/3", *summarize(trials)]) + " |",
            )
        lines.append("")
    lines.extend(
        [
            "## Controlled channel eligibility experiment",
            "",
            "Median count scheduled by deadline. Each competing baseline sees the entire horizon. Only the cyclic scheduler uses minor frames.",
            "",
            "| One-channel share among second devices | Cyclic 100 ms | Cyclic 200 ms | Cyclic 500 ms | " + " | ".join(NAMES) + " |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ],
    )
    for level in (0, 50, 100):
        entries = [
            summarize(frame_data(pairs, sweep, level, f))[0] for f in (100, 200, 500)
        ]
        entries += [
            summarize(group(pairs, f"channel_pairs_{level}", a))[0]
            for a in NAMES
        ]
        lines.append("| " + " | ".join([f"{level}%", *entries]) + " |")
    (OUT / "deadline_stress_tables.md").write_text("\n".join(lines) + "\n")

    fig, axes = plt.subplots(1, 2, figsize=(12, 5.8), layout="constrained")
    for s, label, color in [
        ("alarm_groups", "Grouped alarms", "#126b6c"),
        ("large_payload", "Large payloads", "#a54b1f"),
    ]:
        for a, marker in zip(TRAFFIC, ("o", "s", "^", "D", "X"), strict=True):
            g = group(traffic, s, a)
            x = median(float(r["cpu_s"]) for r in g)
            y = median(100 * int(r["critical"]) / int(r["critical_offered"]) for r in g)
            axes[0].scatter(
                x, y, color=color, marker=marker, s=70, label=f"{label} · {a}",
            )
    axes[0].set(
        xlabel="CPU seconds per 10,000 packets",
        ylabel="Critical packets scheduled on time (%)",
        title="Cost of admitting critical traffic",
        ylim=(0, 108),
    )
    axes[0].legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncols=2, frameon=False)
    for index, (label, color) in enumerate([
        ("Cyclic 100 ms", "#697880"),
        ("Cyclic 200 ms", "#126b6c"),
        ("Cyclic 500 ms", "#a54b1f"),
        ("First-Fit", "#74598b"),
        ("Next-Fit", "#3745a0"),
        ("EDF", "#743553"),
        ("SF-Greedy", "#849140"),
    ]):
        levels = (0, 50, 100)
        rates = []
        for level in levels:
            if label.startswith("Cyclic"):
                frame = int(label.split()[1])
                g = frame_data(pairs, sweep, level, frame)
            else:
                g = group(pairs, f"channel_pairs_{level}", label)
            rates.append(median(int(r["scheduled"]) / 100 for r in g))
        axes[1].bar([i + (index - 3) * 0.12 for i in range(len(levels))], rates,
                    width=0.115, color=color, label=label)
    axes[1].set(
        xlabel="Second devices restricted to one channel (%)",
        ylabel="All packets scheduled on time (%)",
        xticks=(0, 1, 2),
        xticklabels=("0", "50", "100"),
        ylim=(0, 108),
        title="Same arrivals, different frame sizes",
    )
    axes[1].legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncols=3, frameon=False)
    for ax in axes:
        ax.grid(axis="y", alpha=0.22)
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(OUT / "deadline_stress_10k.png", dpi=180)


if __name__ == "__main__":
    main()
