#!/usr/bin/env python3
"""Evaluate deadline-constrained scheduling and APR-bound short-circuiting.

Generates 6 publication-quality figures:
  1. output/deadline_baselines_pdr_comparison.png
  2. output/deadline_baselines_energy_comparison.png
  3. output/deadline_baselines_runtime_scaling.png
  4. output/apr_shortcircuit_efficiency.png
  5. output/cyclic_carryover_dynamics.png
  6. output/comprehensive_evaluation_dashboard.png
"""

import copy
import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import TypedDict

import matplotlib.pyplot as plt
import numpy as np

from baselines import run_all_deadline_baselines
from config_loader import SimConfig, load_config
from lorawan_energy import compute_energy_matrix
from lorawan_toa import compute_toa_matrix
from packet_generator import create_machines, generate_packets
from scheduler.cyclic_hypercycle_wrapper import run_cyclic_hypercycle_scheduler

DASHBOARD_SLACK_FACTOR = 2.0

# Set publication style
plt.rcParams.update(
    {
        "font.family": "serif",
        "font.size": 11,
        "axes.titlesize": 13,
        "axes.labelsize": 12,
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "legend.fontsize": 9,
        "figure.titlesize": 14,
        "figure.dpi": 300,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
    },
)

ALGO_COLORS = {
    "Ours (Cyclic APR-Packing)": "#1f77b4",  # Bold Blue
    "First-Fit (FF-Deadline)": "#2ca02c",  # Forest Green
    "Next-Fit (NF-Deadline)": "#9467bd",
    "Earliest Deadline First (EDF)": "#ff7f0e",  # Bright Orange
    "Smallest SF First (SF-Greedy)": "#17becf",  # Teal Cyan
}

ALGO_MARKERS = {
    "Ours (Cyclic APR-Packing)": "o",
    "First-Fit (FF-Deadline)": "s",
    "Next-Fit (NF-Deadline)": "D",
    "Earliest Deadline First (EDF)": "^",
    "Smallest SF First (SF-Greedy)": "P",
}


class ModeResults(TypedDict):
    """Measurements for a single deadline mode."""

    devices: list[int]
    effective_configs: list[dict]
    packet_counts: list[int]
    data: dict[str, dict[str, list[float | None]]]
    apr_stats: dict[str, list[int]]


def run_experiments(
    device_counts: list[int], base_config: SimConfig,
) -> dict[str, ModeResults]:
    """Run full evaluation suite across device counts."""
    results: dict[str, ModeResults] = {}

    machines = create_machines(base_config)
    hypercycle_ms = base_config.network.hypercycle_duration_ms
    max_demod = base_config.gateway.max_concurrent_demodulations

    print(f"\n{'=' * 72}")
    print("  RUNNING SYSTEMATIC EVALUATION ACROSS TRAFFIC LOADS")
    print(f"{'=' * 72}\n")

    for mode in ["period_mode", "stress_mode"]:
        print(f"--> Evaluating mode: {mode}...")
        results[mode] = {
            "devices": device_counts,
            "packet_counts": [],
            "effective_configs": [],
            "data": {
                algo: {"pdr": [], "admitted": [], "energy": [], "mj_per_admission": [], "time": [], "makespan": []}
                for algo in ALGO_COLORS
            },
            "apr_stats": {"certified": [], "simulated": [], "total": []},
        }

        for devs in device_counts:
            cfg = copy.deepcopy(base_config)
            cfg.traffic.num_end_devices = devs
            if mode == "stress_mode":
                cfg.cyclic_executive.deadline_mode = "slack"
                cfg.traffic.deadline_slack_factor = DASHBOARD_SLACK_FACTOR
            else:
                cfg.cyclic_executive.deadline_mode = "period"

            results[mode]["effective_configs"].append(asdict(cfg))
            pkts = generate_packets(cfg, machines)
            n = len(pkts)
            results[mode]["packet_counts"].append(n)

            airtimes = compute_toa_matrix(pkts, machines, cfg)
            energies = compute_energy_matrix(pkts, machines, cfg, airtimes)

            # 1. Our APR-Packing Cyclic Scheduler
            t0 = time.time()
            cyc_res = run_cyclic_hypercycle_scheduler(
                pkts, machines, airtimes, cfg, E_full=energies,
            )
            cyc_time = time.time() - t0

            cyc_pdr = 100.0 * len(cyc_res.entries) / max(1, n)
            cyc_energy = cyc_res.energy_stats.get("scheduled_energy_mj", 0.0)
            cyc_ms = cyc_res.makespan_ms
            skips = sum(c.get("apr_shortcircuits", 0) for c in cyc_res.cycle_results)
            runs = sum(c.get("packing_runs", 0) for c in cyc_res.cycle_results)

            cyclic_data = results[mode]["data"]["Ours (Cyclic APR-Packing)"]
            cyclic_data["admitted"].append(len(cyc_res.entries))
            cyclic_data["mj_per_admission"].append(cyc_energy / len(cyc_res.entries) if cyc_res.entries else None)
            cyclic_data["pdr"].append(cyc_pdr)
            results[mode]["data"]["Ours (Cyclic APR-Packing)"]["energy"].append(
                cyc_energy,
            )
            results[mode]["data"]["Ours (Cyclic APR-Packing)"]["time"].append(cyc_time)
            results[mode]["data"]["Ours (Cyclic APR-Packing)"]["makespan"].append(
                cyc_ms,
            )
            results[mode]["apr_stats"]["certified"].append(skips)
            results[mode]["apr_stats"]["simulated"].append(runs)
            results[mode]["apr_stats"]["total"].append(skips + runs)

            # Compare the four deadline-aware baselines
            baseline_res = run_all_deadline_baselines(
                pkts, machines, airtimes, hypercycle_ms, max_demod, energies,
            )
            for b_name, b_val in baseline_res.items():
                admitted = b_val["scheduled_count"]
                results[mode]["data"][b_name]["admitted"].append(admitted)
                results[mode]["data"][b_name]["mj_per_admission"].append(b_val["energy_mj"] / admitted if admitted else None)
                results[mode]["data"][b_name]["pdr"].append(b_val["pdr_pct"])
                results[mode]["data"][b_name]["energy"].append(b_val["energy_mj"])
                results[mode]["data"][b_name]["time"].append(b_val["runtime_s"])
                results[mode]["data"][b_name]["makespan"].append(b_val["makespan_ms"])

            print(
                f"  Devs={devs:3d} (n={n:3d}) | Cyclic PDR={cyc_pdr:5.1f}%, Time={cyc_time:.3f}s | APR certified={skips}, runs={runs}",
            )

    return results


def plot_graphs(results: dict[str, ModeResults], base_config: SimConfig) -> None:
    """Render all 6 graphs and save to output/."""
    Path("output").mkdir(exist_ok=True)
    devs = results["stress_mode"]["devices"]
    packet_counts = results["stress_mode"]["packet_counts"]
    slack_factor = results["stress_mode"]["effective_configs"][0]["traffic"]["deadline_slack_factor"]
    stress = f"slack ×{slack_factor:.1f}"
    hypercycle_ms = base_config.network.hypercycle_duration_ms
    max_demod = base_config.gateway.max_concurrent_demodulations

    # ──────────────────────────────────────────────────────────────────
    # Graph 1: PDR Comparison under Stress
    # ──────────────────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(8.5, 5))
    for algo, vals in results["stress_mode"]["data"].items():
        ax.plot(
            devs,
            vals["pdr"],
            label=algo,
            color=ALGO_COLORS[algo],
            marker=ALGO_MARKERS[algo],
            linewidth=2.0 if "Ours" in algo else 1.5,
            markersize=7 if "Ours" in algo else 6,
        )
    ax.set_xlabel("Number of End-Devices (Traffic Load)")
    ax.set_ylabel("Packets scheduled on time (%)")
    ax.set_title(
        f"On-time scheduling ({stress})",
    )
    ax.set_xticks(devs)
    ax.set_xticklabels(
        [f"{d}\n(n={p})" for d, p in zip(devs, packet_counts, strict=False)],
    )
    ax.grid(visible=True, linestyle="--", alpha=0.6)
    ax.legend(frameon=True, facecolor="white", framealpha=0.9, loc="upper right")
    plt.savefig("output/deadline_baselines_pdr_comparison.png")
    plt.close()
    print("  [1/6] Generated: output/deadline_baselines_pdr_comparison.png")

    # ──────────────────────────────────────────────────────────────────
    # Graph 2: Energy Consumption Comparison
    # ──────────────────────────────────────────────────────────────────
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    for algo, vals in results["period_mode"]["data"].items():
        ax1.plot(
            devs,
            vals["energy"],
            label=algo,
            color=ALGO_COLORS[algo],
            marker=ALGO_MARKERS[algo],
            linewidth=2.0 if "Ours" in algo else 1.5,
            markersize=7 if "Ours" in algo else 6,
        )
    ax1.set_xlabel("Number of End-Devices (Traffic Load)")
    ax1.set_ylabel("Energy attributed to admitted packets (mJ)")
    ax1.set_title("(a) Normal Periodic Traffic (Period Mode)")
    ax1.set_xticks(devs)
    ax1.grid(visible=True, linestyle="--", alpha=0.6)
    ax1.legend(frameon=True, facecolor="white", framealpha=0.9, fontsize=8)

    for algo, vals in results["stress_mode"]["data"].items():
        ax2.plot(
            devs,
            vals["energy"],
            label=algo,
            color=ALGO_COLORS[algo],
            marker=ALGO_MARKERS[algo],
            linewidth=2.0 if "Ours" in algo else 1.5,
            markersize=7 if "Ours" in algo else 6,
        )
    ax2.set_xlabel("Number of End-Devices (Traffic Load)")
    ax2.set_ylabel("Energy attributed to admitted packets (mJ)")
    ax2.set_title(f"(b) Congested traffic ({stress})")
    ax2.set_xticks(devs)
    ax2.grid(visible=True, linestyle="--", alpha=0.6)
    ax2.legend(frameon=True, facecolor="white", framealpha=0.9, fontsize=8)

    plt.suptitle(
        "Modeled Class A cycle energy of admitted packets",
        fontsize=13,
        y=1.02,
    )
    plt.tight_layout()
    plt.savefig("output/deadline_baselines_energy_comparison.png", bbox_inches="tight")
    plt.close()
    print("  [2/6] Generated: output/deadline_baselines_energy_comparison.png")

    # ──────────────────────────────────────────────────────────────────
    # Graph 3: Runtime Scaling
    # ──────────────────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(8.5, 5))
    for algo, vals in results["period_mode"]["data"].items():
        ax.plot(
            devs,
            vals["time"],
            label=algo,
            color=ALGO_COLORS[algo],
            marker=ALGO_MARKERS[algo],
            linewidth=2.0 if "Ours" in algo else 1.5,
            markersize=7 if "Ours" in algo else 6,
        )
    ax.set_yscale("log")
    ax.set_xlabel("Number of End-Devices")
    ax.set_ylabel("Execution Time (seconds, log scale)")
    ax.set_title("Figure 3: Algorithm Execution Runtime & Scheduling Latency")
    ax.set_xticks(devs)
    ax.grid(visible=True, linestyle="--", alpha=0.6, which="both")
    ax.legend(frameon=True, facecolor="white", framealpha=0.9, loc="upper left")
    plt.savefig("output/deadline_baselines_runtime_scaling.png")
    plt.close()
    print("  [3/6] Generated: output/deadline_baselines_runtime_scaling.png")

    # ──────────────────────────────────────────────────────────────────
    # Graph 4: APR Bound Short-Circuit Efficiency (Stacked Bars)
    # ──────────────────────────────────────────────────────────────────
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5.5))
    x = np.arange(len(devs))
    width = 0.55

    # (a) Period Mode (Normal traffic)
    apr_data_p = results["period_mode"]["apr_stats"]
    cert_p = np.array(apr_data_p["certified"])
    sim_p = np.array(apr_data_p["simulated"])
    tot_p = np.array(apr_data_p["total"])
    pct_cert_p = 100.0 * cert_p / np.maximum(1, tot_p)
    pct_sim_p = 100.0 * sim_p / np.maximum(1, tot_p)

    ax1.bar(
        x,
        pct_cert_p,
        width,
        label="Constructive admission",
        color="#2ca02c",
        edgecolor="black",
    )
    ax1.bar(
        x,
        pct_sim_p,
        width,
        bottom=pct_cert_p,
        label="Required Packing Simulation",
        color="#ff7f0e",
        edgecolor="black",
    )
    ax1.set_xlabel("Number of End-Devices")
    ax1.set_ylabel("Percentage of Admission Attempts (%)")
    ax1.set_title("(a) Normal Periodic Traffic (Period Mode)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(
        [
            f"{d} Devs\n(n={p})"
            for d, p in zip(devs, results["period_mode"]["packet_counts"], strict=False)
        ],
        fontsize=9,
    )
    ax1.set_ylim(0, 115)
    ax1.grid(axis="y", linestyle="--", alpha=0.6)
    ax1.legend(
        frameon=True, facecolor="white", framealpha=0.9, fontsize=8, loc="lower right",
    )

    for i in range(len(x)):
        ax1.text(
            x[i],
            pct_cert_p[i] / 2,
            f"{pct_cert_p[i]:.0f}%\n({cert_p[i]}/{tot_p[i]})",
            ha="center",
            va="center",
            color="white",
            fontweight="bold",
            fontsize=8,
        )

    # (b) Stress Mode (Congested traffic with tight deadlines)
    apr_data_s = results["stress_mode"]["apr_stats"]
    cert_s = np.array(apr_data_s["certified"])
    sim_s = np.array(apr_data_s["simulated"])
    tot_s = np.array(apr_data_s["total"])
    pct_cert_s = 100.0 * cert_s / np.maximum(1, tot_s)
    pct_sim_s = 100.0 * sim_s / np.maximum(1, tot_s)

    ax2.bar(
        x,
        pct_cert_s,
        width,
        label="Constructive admission",
        color="#2ca02c",
        edgecolor="black",
    )
    ax2.bar(
        x,
        pct_sim_s,
        width,
        bottom=pct_cert_s,
        label="Required Packing Simulation",
        color="#ff7f0e",
        edgecolor="black",
    )
    ax2.set_xlabel("Number of End-Devices")
    ax2.set_ylabel("Percentage of Admission Attempts (%)")
    ax2.set_title(f"(b) Congested traffic ({stress})")
    ax2.set_xticks(x)
    ax2.set_xticklabels(
        [
            f"{d} Devs\n(n={p})"
            for d, p in zip(devs, results["stress_mode"]["packet_counts"], strict=False)
        ],
        fontsize=9,
    )
    ax2.set_ylim(0, 115)
    ax2.grid(axis="y", linestyle="--", alpha=0.6)
    ax2.legend(
        frameon=True, facecolor="white", framealpha=0.9, fontsize=8, loc="lower right",
    )

    min_label_pct = 15
    for i in range(len(x)):
        if pct_cert_s[i] > min_label_pct:
            ax2.text(
                x[i],
                pct_cert_s[i] / 2,
                f"{pct_cert_s[i]:.0f}%\n({cert_s[i]})",
                ha="center",
                va="center",
                color="white",
                fontweight="bold",
                fontsize=8,
            )
        if pct_sim_s[i] > min_label_pct:
            ax2.text(
                x[i],
                pct_cert_s[i] + pct_sim_s[i] / 2,
                f"{pct_sim_s[i]:.0f}%\n({sim_s[i]})",
                ha="center",
                va="center",
                color="white",
                fontweight="bold",
                fontsize=8,
            )

    plt.suptitle("Frame Admission by Method", fontsize=13, y=1.02)
    plt.tight_layout()
    plt.savefig("output/apr_shortcircuit_efficiency.png", bbox_inches="tight")
    plt.close()
    print("  [4/6] Generated: output/apr_shortcircuit_efficiency.png")

    # ──────────────────────────────────────────────────────────────────
    # Graph 5: Cyclic Carryover Dynamics
    # ──────────────────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(9, 5))
    # Run a single stress instance with carryover to get per-cycle breakdown
    cfg_cycle = copy.deepcopy(base_config)
    cfg_cycle.traffic.num_end_devices = 50
    cfg_cycle.cyclic_executive.deadline_mode = "slack"
    cfg_cycle.traffic.deadline_slack_factor = slack_factor
    machines = create_machines(cfg_cycle)
    pkts = generate_packets(cfg_cycle, machines)
    airtimes = compute_toa_matrix(pkts, machines, cfg_cycle)
    energy = compute_energy_matrix(pkts, machines, cfg_cycle, airtimes)
    cyc_res = run_cyclic_hypercycle_scheduler(
        pkts, machines, airtimes, cfg_cycle, E_full=energy,
    )

    cycles = [c["cycle_index"] for c in cyc_res.cycle_results]
    arrivals = [c["num_arrivals"] for c in cyc_res.cycle_results]
    scheduled = [c["num_scheduled"] for c in cyc_res.cycle_results]
    carried_in = [c["num_carried_in"] for c in cyc_res.cycle_results]
    drops = [c["num_dropped"] for c in cyc_res.cycle_results]

    cx = np.arange(len(cycles))
    cw = 0.2

    ax.bar(
        cx - 1.5 * cw,
        arrivals,
        cw,
        label="New Arrivals",
        color="#1f77b4",
        edgecolor="black",
    )
    ax.bar(
        cx - 0.5 * cw,
        carried_in,
        cw,
        label="Carried In (Next Hop)",
        color="#9467bd",
        edgecolor="black",
    )
    ax.bar(
        cx + 0.5 * cw,
        scheduled,
        cw,
        label="Scheduled",
        color="#2ca02c",
        edgecolor="black",
    )
    ax.bar(
        cx + 1.5 * cw,
        drops,
        cw,
        label="Unscheduled this frame",
        color="#d62728",
        edgecolor="black",
    )

    ax.set_xlabel("Minor Cycle Index (tau = 10s)")
    ax.set_ylabel("Packet Count")
    ax.set_title(
        f"Cyclic carryover across frames (50 devices, {stress})",
    )
    ax.set_xticks(cx)
    ax.set_xticklabels(
        [f"Cycle {i}\n[{i * 10}-{(i + 1) * 10}s]" for i in cycles], fontsize=8,
    )
    ax.grid(axis="y", linestyle="--", alpha=0.6)
    ax.legend(frameon=True, facecolor="white", framealpha=0.9, loc="upper right")
    plt.savefig("output/cyclic_carryover_dynamics.png")
    plt.close()
    print("  [5/6] Generated: output/cyclic_carryover_dynamics.png")

    # ──────────────────────────────────────────────────────────────────
    # Graph 6: Comprehensive 2x3 Evaluation Dashboard
    # ──────────────────────────────────────────────────────────────────
    fig, axs = plt.subplots(2, 3, figsize=(16, 9))

    # (a) PDR in Stress Mode
    for algo, vals in results["stress_mode"]["data"].items():
        axs[0, 0].plot(
            devs,
            vals["pdr"],
            label=algo,
            color=ALGO_COLORS[algo],
            marker=ALGO_MARKERS[algo],
            linewidth=1.8 if "Ours" in algo else 1.2,
        )
    axs[0, 0].set_title(f"(a) Packets scheduled on time ({stress})")
    axs[0, 0].set_xlabel("End-Devices")
    axs[0, 0].set_ylabel("Scheduled / offered (%)")
    axs[0, 0].grid(visible=True, linestyle="--", alpha=0.5)

    # (b) Energy Consumption in Stress Mode with Deadlines
    for algo, vals in results["stress_mode"]["data"].items():
        axs[0, 1].plot(
            devs,
            vals["energy"],
            label=algo,
            color=ALGO_COLORS[algo],
            marker=ALGO_MARKERS[algo],
            linewidth=1.8 if "Ours" in algo else 1.2,
        )
    axs[0, 1].set_title(f"(b) Admitted-packet energy ({stress})")
    axs[0, 1].set_xlabel("End-Devices")
    axs[0, 1].set_ylabel("Energy (mJ)")
    axs[0, 1].grid(visible=True, linestyle="--", alpha=0.5)

    # (c) Scheduling Runtime (log scale)
    for algo, vals in results["period_mode"]["data"].items():
        axs[0, 2].plot(
            devs,
            vals["time"],
            label=algo,
            color=ALGO_COLORS[algo],
            marker=ALGO_MARKERS[algo],
            linewidth=1.8 if "Ours" in algo else 1.2,
        )
    axs[0, 2].set_yscale("log")
    axs[0, 2].set_title("(c) Scheduling runtime (period deadlines)")
    axs[0, 2].set_xlabel("End-Devices")
    axs[0, 2].set_ylabel("Time (s, log scale)")
    axs[0, 2].grid(visible=True, linestyle="--", alpha=0.5, which="both")

    # (d) Makespan Comparison
    for algo, vals in results["period_mode"]["data"].items():
        axs[1, 0].plot(
            devs,
            vals["makespan"],
            label=algo,
            color=ALGO_COLORS[algo],
            marker=ALGO_MARKERS[algo],
            linewidth=1.8 if "Ours" in algo else 1.2,
        )
    axs[1, 0].set_title("(d) Last finish (period deadlines)")
    axs[1, 0].set_xlabel("End-Devices")
    axs[1, 0].set_ylabel("Span (ms)")
    axs[1, 0].grid(visible=True, linestyle="--", alpha=0.5)

    # (e) APR Fast-Path vs Simulation Fallback (Stress Mode)
    apr_data_s = results["stress_mode"]["apr_stats"]
    cert_s = np.array(apr_data_s["certified"])
    sim_s = np.array(apr_data_s["simulated"])
    tot_s = np.array(apr_data_s["total"])
    pct_cert_s = 100.0 * cert_s / np.maximum(1, tot_s)
    pct_sim_s = 100.0 * sim_s / np.maximum(1, tot_s)

    axs[1, 1].bar(
        x,
        pct_cert_s,
        width,
        label="Constructive admission",
        color="#2ca02c",
        edgecolor="black",
    )
    axs[1, 1].bar(
        x,
        pct_sim_s,
        width,
        bottom=pct_cert_s,
        label="Simulation Fallback Solver",
        color="#ff7f0e",
        edgecolor="black",
    )
    axs[1, 1].set_title(f"(e) Admission method ({stress})")
    axs[1, 1].set_xlabel("End-Devices")
    axs[1, 1].set_ylabel("Admission attempts (%)")
    axs[1, 1].set_xticks(x)
    axs[1, 1].set_xticklabels(devs)
    axs[1, 1].set_ylim(0, 115)
    axs[1, 1].grid(axis="y", linestyle="--", alpha=0.5)
    axs[1, 1].legend(fontsize=8, loc="lower right")

    # (f) Peak Machine Load Makespan across ALL algorithms
    cfg_def = copy.deepcopy(base_config)
    pkts_def = generate_packets(cfg_def, machines)
    default_airtimes = compute_toa_matrix(pkts_def, machines, cfg_def)
    default_energies = compute_energy_matrix(
        pkts_def, machines, cfg_def, default_airtimes,
    )
    base_def = run_all_deadline_baselines(
        pkts_def, machines, default_airtimes, hypercycle_ms, max_demod, default_energies,
    )
    cyc_def = run_cyclic_hypercycle_scheduler(
        pkts_def, machines, default_airtimes, cfg_def, E_full=default_energies,
    )

    algos = list(ALGO_COLORS.keys())
    cyclic_loads = [0] * len(machines)
    for entry in cyc_def.entries:
        cyclic_loads[entry.machine_id] += entry.finish_time - entry.start_time
    mach_loads = [
        max(cyclic_loads),
        *(base_def[name]["result"].machine_makespan_ms for name in algos[1:]),
    ]

    colors = [ALGO_COLORS[a] for a in algos]
    short_names = ["Ours", "FF", "NF", "EDF", "SF-Greedy"]
    bx = np.arange(len(algos))
    bars = axs[1, 2].bar(bx, mach_loads, width=0.55, color=colors, edgecolor="black")
    axs[1, 2].set_title(f"(f) Peak machine load ({cfg_def.cyclic_executive.deadline_mode} deadlines)")
    axs[1, 2].set_xlabel("Algorithm")
    axs[1, 2].set_ylabel("Max Machine Load (ms)")
    axs[1, 2].set_xticks(bx)
    axs[1, 2].set_xticklabels(short_names, fontsize=8)
    axs[1, 2].grid(axis="y", linestyle="--", alpha=0.5)
    for bar, val in zip(bars, mach_loads, strict=False):
        axs[1, 2].text(
            bar.get_x() + bar.get_width() / 2,
            val + 300,
            f"{val}ms",
            ha="center",
            va="bottom",
            fontsize=7.5,
            fontweight="bold",
        )

    # Global legend at the top
    handles, labels = axs[0, 0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=3,
        bbox_to_anchor=(0.5, -0.05),
        fontsize=9,
        frameon=True,
    )

    plt.tight_layout()
    plt.savefig("output/comprehensive_evaluation_dashboard.png", bbox_inches="tight")
    plt.close()
    print("  [6/6] Generated: output/comprehensive_evaluation_dashboard.png")


def main() -> None:
    """Generate the benchmark figures."""
    config = load_config("config.json")
    device_counts = [20, 40, 50, 60, 80, 100, 120]
    results = run_experiments(device_counts, config)

    # Save raw json results
    destination = Path("output/dashboard/deadline_evaluation_results.json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w") as f:
        json.dump(results, f, indent=2)
    print(f"\n  Raw benchmark metrics saved to {destination}")

    # Generate graphs
    print("\n  Generating graphs...")
    plot_graphs(results, config)
    print(f"\n{'=' * 72}")
    print("  ALL 6 GRAPHS SUCCESSFULLY CREATED IN output/")
    print(f"{'=' * 72}\n")


if __name__ == "__main__":
    main()
