"""Plot the measured packet-count sweep from benchmark_deadline_stress.py --suite scaling."""

import csv
from math import isfinite, isnan
from pathlib import Path
from statistics import median

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, MaxNLocator

from benchmark_deadline_stress import NAMES, SEEDS

OUTPUT = Path("output/packet_scaling")
COUNTS = [1000, 5000, 10000, 20000, 50000]
SCENARIOS = {"alarm_groups": "Grouped alarms", "large_payload": "Large payload bursts"}
ALGORITHMS = ["Cyclic", "Priority EDF", *NAMES]
LABELS = [
    "Cyclic (ours)",
    "Priority EDF",
    "First-fit",
    "EDF",
    "Longest first",
    "Shortest first",
    "Lowest SF",
]
COLORS = ["#006c65", "#3445a3", "#b96512", "#5086ac", "#a54366", "#78783d", "#63566e"]
MARKERS = ["o", "^", "s", "D", "v", "P", "X"]
STYLES = ["-", "--", "-.", ":", "--", "-.", ":"]
# Chart titles, axis labels, source columns, conversion factors and numeric precision.
METRICS = [
    (
        "machine_makespan",
        "Machine-load makespan",
        "Busiest machine airtime (s)",
        "max_machine_load_ms",
        0.001,
        2,
        "Total airtime assigned to the busiest channel / spreading-factor pair over the full run.",
    ),
    (
        "calendar_makespan",
        "Timeline makespan",
        "Last packet finish (s from time zero)",
        "last_finish_ms",
        0.001,
        3,
        "Last finish among admitted packets. Zoomed axes reflect the distinct 200 s and 400 s traffic horizons.",
    ),
    (
        "total_energy",
        "Total modeled energy",
        "Admitted packet energy (J)",
        "energy_mj",
        0.001,
        2,
        "Sum of modeled Class A device-cycle energy for admitted packets. More admissions can increase the total.",
    ),
    (
        "energy_per_packet",
        "Energy per on-time packet",
        "Modeled energy (mJ / admission)",
        "mj_per_scheduled",
        1,
        2,
        "Total admitted device-cycle energy divided by on-time admissions in each run; packet mix can differ.",
    ),
    (
        "planning_time",
        "Scheduling computation time",
        "Planning time (CPU s, log scale)",
        "cpu_s",
        1,
        2,
        "Full-schedule process CPU time, excluding input generation and independent validation. Logarithmic time axis.",
    ),
    (
        "on_time_packets",
        "Packets scheduled by deadline",
        "On-time admissions (packets)",
        "scheduled",
        1,
        0,
        "Count of offered packets admitted on time. A smaller load or energy total can accompany fewer admissions.",
    ),
    (
        "critical_admission",
        "Critical packets scheduled by deadline",
        "Critical packets on time (%)",
        "critical",
        1,
        2,
        "Percentage of offered priority-10 packets admitted on time, calculated separately on each traffic seed.",
    ),
]


Runs = dict[tuple[str, str, int, int], dict[str, str]]


def load_runs() -> Runs:
    """Index measured rows by scenario, algorithm, packet count and seed."""
    with Path("output/deadline_packet_scaling.csv").open() as source:
        rows = list(csv.DictReader(source))
    runs = {
        (r["scenario"], r["algorithm"], int(r["offered"]), int(r["seed"])): r
        for r in rows
    }
    expected = len(SEEDS) * len(COUNTS) * len(ALGORITHMS) * len(SCENARIOS)
    if len(runs) != len(rows) or len(rows) != expected:
        msg = "Expected one result per algorithm, scenario, seed and packet count"
        raise ValueError(msg)
    return runs


def points(
    runs: Runs, scenario: str, algorithm: str, field: str, factor: float,
) -> list[float]:
    """Compute paired-seed medians for each packet count."""
    result = []
    for count in COUNTS:
        trials = [runs[scenario, algorithm, count, seed] for seed in SEEDS]
        if any(r["status"] != "ok" for r in trials):
            result.append(float("nan"))
        elif field == "critical":
            result.append(
                median(100 * int(r[field]) / int(r["critical_offered"]) for r in trials),
            )
        else:
            result.append(median(float(r[field]) * factor for r in trials))
    return result


def main() -> None:
    """Generate the benchmark figures."""
    runs = load_runs()
    OUTPUT.mkdir(exist_ok=True)
    plt.rcParams.update(
        {
            "font.size": 10,
            "text.color": "#193242",
            "axes.labelcolor": "#193242",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": "#87949d",
            "pdf.fonttype": 42,
        },
    )
    with PdfPages(OUTPUT / "large_packet_comparison.pdf") as bundle:
        for stem, title, unit, field, factor, precision, subtitle in METRICS:
            fig, axes = plt.subplots(
                1, 2, figsize=(12, 6.7), sharey=field != "last_finish_ms",
            )
            fig.subplots_adjust(
                left=0.085, right=0.97, top=0.77, bottom=0.35, wspace=0.23,
            )
            fig.text(0.04, 0.94, title, fontsize=22, weight="bold")
            fig.text(0.04, 0.88, subtitle, fontsize=11)
            ends = {}
            observed = []
            for ax, (scenario, name) in zip(axes, SCENARIOS.items(), strict=False):
                ends[scenario] = []
                for i, alg in enumerate(ALGORITHMS):
                    y = points(runs, scenario, alg, field, factor)
                    ends[scenario].append(y[-1])
                    observed.extend(v for v in y if isfinite(v))
                    ax.plot(
                        COUNTS,
                        y,
                        color=COLORS[i],
                        marker=MARKERS[i],
                        linestyle=STYLES[i],
                        linewidth=2.7 if i == 0 else 1.65,
                        markersize=5,
                        zorder=10 - i,
                        markerfacecolor="white",
                        markeredgewidth=1.3,
                    )
                ax.set_title(name, loc="left", weight="bold", fontsize=13)
                ax.set_xscale("log")
                ax.set_xticks(COUNTS, ["1k", "5k", "10k", "20k", "50k"])
                ax.minorticks_off()
                ax.set_xlabel("Packets offered (log scale)")
                ax.grid(axis="y", alpha=0.2)
                ax.set_axisbelow(True)
                if field == "cpu_s":
                    ax.set_yscale("log")
                elif field == "critical":
                    ax.set_ylim(0, 105)
                elif field == "last_finish_ms":
                    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.3f}"))
                    ax.yaxis.set_major_locator(MaxNLocator(5))
            if field not in ("cpu_s", "critical", "last_finish_ms"):
                axes[0].set_ylim(0, max(observed) * 1.08)
            axes[0].set_ylabel(unit)
            fig.text(0.04, 0.208, "At 50,000 packets", weight="bold", fontsize=11)
            for j, name in enumerate(SCENARIOS.values()):
                fig.text(0.04, 0.117 - j * 0.046, name, fontsize=9)
            for i, label in enumerate(LABELS):
                x = 0.25 + i * 0.108
                fig.add_artist(
                    Line2D(
                        [x - 0.022, x, x + 0.022],
                        [0.204] * 3,
                        transform=fig.transFigure,
                        color=COLORS[i],
                        linestyle=STYLES[i],
                        marker=MARKERS[i],
                        markevery=[1],
                        markersize=4,
                        markerfacecolor="white",
                    ),
                )
                fig.text(
                    x,
                    0.164,
                    label,
                    color=COLORS[i],
                    weight="bold",
                    ha="center",
                    fontsize=10,
                )
                for j, scenario in enumerate(SCENARIOS):
                    v = ends[scenario][i]
                    display = f"{v:,.{precision}f}" if not isnan(v) else "cutoff"
                    fig.text(x, 0.117 - j * 0.046, display, ha="center", fontsize=10)
            fig.text(
                0.04,
                0.019,
                "Median of three paired device populations per point (seeds 17, 42, 73).",
                fontsize=9,
                color="#566875",
            )
            fig.savefig(OUTPUT / f"{stem}.png", dpi=180)
            bundle.savefig(fig)
            plt.close(fig)


if __name__ == "__main__":
    main()
