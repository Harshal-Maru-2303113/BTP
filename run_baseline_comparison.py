#!/usr/bin/env python3
"""Baseline Comparison Runner.

Runs all four baseline algorithms and the 2-approximation algorithm on the
same LoRaWAN scheduling instance, computes metrics, and prints a comparison
table. Optionally runs the ILP solver for the exact optimum.

Usage:
    python run_baseline_comparison.py [--ilp] [--config config.json]
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from approximation.binary_search import find_2approx_assignment
from approximation.graph_utils import compute_loads
from baselines import (
    ALL_BASELINES,
    greedy_least_loaded,
    max_min,
    min_min,
    random_assignment,
    run_all_deadline_baselines,
)
from config_loader import load_config
from data_structures import INF
from lorawan_energy import compute_energy_matrix
from lorawan_toa import compute_cost_matrix, compute_toa_matrix
from packet_generator import create_machines, generate_packets
from scheduler.cyclic_hypercycle_wrapper import run_cyclic_hypercycle_scheduler
from scheduler.energy_optimizer import energy_optimal_downshift
from validator.bruteforce_comparator import theoretical_lower_bound


def main() -> None:
    """Compare schedulers on a common instance and save their results."""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Baseline Comparison Runner")
    parser.add_argument("--config", "-c", default="config.json")
    parser.add_argument("--ilp", action="store_true", help="Run ILP for exact OPT")
    args = parser.parse_args()

    config = load_config(args.config)

    print("=" * 72)
    print("  BASELINE COMPARISON — LoRaWAN Hypercycle Scheduler")
    print("=" * 72)

    # ── Generate instance ─────────────────────────────────────────────
    machines = create_machines(config)
    packets = generate_packets(config, machines)
    n = len(packets)
    m = len(machines)

    airtimes = compute_toa_matrix(packets, machines, config)
    costs = compute_cost_matrix(airtimes, m)
    energies = compute_energy_matrix(packets, machines, config, airtimes)
    b = 1.0 + 1.0 / m if m > 0 else 2.0
    horizon_ms = config.network.hypercycle_duration_ms

    print(f"\n  Instance: n={n} packets, m={m} machines")
    print(f"  Hypercycle: {horizon_ms} ms")

    finite_toas = [airtimes[i][j] for i in range(n) for j in range(m) if airtimes[i][j] < INF]
    if finite_toas:
        print(f"  ToA range: [{min(finite_toas)}, {max(finite_toas)}] ms")
        print(f"  Mean ToA:  {sum(finite_toas) / len(finite_toas):.1f} ms")

    # ── Run 2-Approximation (our algorithm) ───────────────────────────
    print(f"\n{'─' * 72}")
    print("  Running 2-Approximation (Gairing–Monien–Woclaw + Phase 1.5 Energy Opt)...")
    t0 = time.time()
    alpha_2approx, w_star = find_2approx_assignment(n, m, airtimes, costs, b, H_ms=horizon_ms)
    if alpha_2approx is not None and getattr(
        config.energy, "enable_energy_optimization", True,
    ):
        alpha_2approx, _energy_stats = energy_optimal_downshift(
            n,
            m,
            airtimes,
            energies,
            alpha_2approx,
            w_star,
            machines,
            H_ms=horizon_ms,
        )
    t_2approx = time.time() - t0

    if alpha_2approx is not None:
        makespan_2approx = max(compute_loads(n, m, airtimes, alpha_2approx))
        energy_2approx = sum(
            energies[i][alpha_2approx[i]] for i in range(n) if energies[i][alpha_2approx[i]] < INF
        )
    else:
        makespan_2approx = None
        energy_2approx = None

    print(f"  Makespan: {makespan_2approx} ms   w*={w_star}   Time: {t_2approx:.4f}s")

    # ── Run all baselines ─────────────────────────────────────────────
    print(f"\n{'─' * 72}")
    print("  Running baseline algorithms...\n")

    baseline_results = {}
    for name in ALL_BASELINES:
        t0 = time.time()
        if name == "Random Assignment":
            alpha, makespan = random_assignment(n, m, airtimes, seed=42)
            # Also run 10 random seeds and take average
            random_makespans = []
            for seed in range(10):
                a, ms = random_assignment(n, m, airtimes, seed=seed)
                if a is not None:
                    random_makespans.append(ms)
        elif name == "Greedy Least-Loaded":
            alpha, makespan = greedy_least_loaded(n, m, airtimes)
            random_makespans = None
        elif name == "Min-Min":
            alpha, makespan = min_min(n, m, airtimes)
            random_makespans = None
        elif name == "Max-Min":
            alpha, makespan = max_min(n, m, airtimes)
            random_makespans = None

        elapsed = time.time() - t0
        baseline_results[name] = {
            "alpha": alpha,
            "makespan": makespan,
            "feasible": alpha is not None,
            "time_s": elapsed,
            "random_makespans": random_makespans,
        }
        if alpha is not None:
            loads = [0] * m
            for i in range(n):
                loads[alpha[i]] += airtimes[i][alpha[i]]
            used_machines = sum(1 for load in loads if load > 0)
            max_load = max(loads)
            min_load = min(load for load in loads if load > 0) if used_machines > 0 else 0
            baseline_results[name]["used_machines"] = used_machines
            baseline_results[name]["max_load"] = max_load
            baseline_results[name]["min_nonzero_load"] = min_load
            baseline_results[name]["energy_mj"] = sum(
                energies[i][alpha[i]] for i in range(n) if energies[i][alpha[i]] < INF
            )

    # ── Optional ILP ──────────────────────────────────────────────────
    ilp_opt = None
    ilp_proven = False
    lower_bound = max(w_star, theoretical_lower_bound(n, m, airtimes))
    print(f"\n  Proven lower bound on OPT: {lower_bound} ms")
    if args.ilp:
        print(f"{'─' * 72}")
        print("  Running ILP solver for exact OPT...")
        try:
            # Optional solver dependencies may be absent.
            from validator.ilp_solver import ilp_optimal_makespan

            t0 = time.time()
            ilp_opt, _, ilp_proven = ilp_optimal_makespan(n, m, airtimes, time_limit_s=30)
            t_ilp = time.time() - t0
            opt_label = (
                "Exact OPT" if ilp_proven else "Best found (time limit, not proven)"
            )
            print(f"  {opt_label}: {ilp_opt} ms   Time: {t_ilp:.3f}s")
        except Exception:
            logging.getLogger(__name__).exception("Optional ILP comparison failed")

    # ── Print comparison table ────────────────────────────────────────
    print(f"\n{'=' * 72}")
    print("  COMPARISON RESULTS")
    print(f"{'=' * 72}\n")

    # Header
    if ilp_opt:
        header = f"{'Algorithm':<28} {'Makespan (ms)':>14} {'Ratio (LB)':>12} {'vs ILP':>10} {'Time (s)':>10}"
    else:
        header = f"{'Algorithm':<28} {'Makespan (ms)':>14} {'Ratio (LB)':>12} {'Time (s)':>10}"
    print(header)
    print("─" * len(header))

    if ilp_opt:
        label = "Exact OPT (ILP)" if ilp_proven else "Best found (not proven)"
        print(
            f"{label:.<28} {ilp_opt:>14} {ilp_opt / lower_bound:>12.3f} {'1.000':>10} {'—':>10}",
        )

    # Our algorithm
    if makespan_2approx is not None:
        ratio_str = f"{makespan_2approx / lower_bound:.3f}"
        if ilp_opt:
            opt_str = f"{makespan_2approx / ilp_opt:.4f}"
            print(
                f"{'★ 2-Approx (Ours)':.<28} {makespan_2approx:>14} {ratio_str:>12} {opt_str:>10} {t_2approx:>10.4f}",
            )
        else:
            print(
                f"{'★ 2-Approx (Ours)':.<28} {makespan_2approx:>14} {ratio_str:>12} {t_2approx:>10.4f}",
            )
    else:
        print(f"{'★ 2-Approx (Ours)':.<28} {'INFEASIBLE':>14}")

    # Baselines
    for name in ["Min-Min", "Max-Min", "Greedy Least-Loaded", "Random Assignment"]:
        res = baseline_results[name]
        if res["feasible"]:
            ms = res["makespan"]
            ratio = ms / lower_bound
            ratio_str = f"{ratio:.3f}"
            time_str = f"{res['time_s']:.4f}"
            extra = ""
            if name == "Random Assignment" and res.get("random_makespans"):
                avg_ms = sum(res["random_makespans"]) / len(res["random_makespans"])
                extra = f"  (avg 10 seeds: {avg_ms:.0f} ms)"
            if ilp_opt:
                opt_str = f"{ms / ilp_opt:.4f}"
                print(
                    f"{'  ' + name:.<28} {ms:>14} {ratio_str:>12} {opt_str:>10} {time_str:>10}{extra}",
                )
            else:
                print(
                    f"{'  ' + name:.<28} {ms:>14} {ratio_str:>12} {time_str:>10}{extra}",
                )
        else:
            print(f"{'  ' + name:.<28} {'INFEASIBLE':>14}")

    # ── Energy Comparison Table ───────────────────────────────────────
    if energy_2approx is not None:
        print(f"\n{'=' * 72}")
        print("  RADIO ENERGY CONSUMPTION (Casals et al. 2017)")
        print(f"{'=' * 72}\n")
        e_header = f"{'Algorithm':<28} {'Energy (mJ)':>14} {'Avg mJ/pkt':>12} {'vs 2-Approx':>14}"
        print(e_header)
        print("─" * len(e_header))
        print(
            f"{'★ 2-Approx (Phase 1.5)':.<28} {energy_2approx:>14.1f} {energy_2approx / n:>12.1f} {'1.00× (base)':>14}",
        )

        for name in ["Min-Min", "Max-Min", "Greedy Least-Loaded", "Random Assignment"]:
            res = baseline_results[name]
            if res.get("energy_mj") is not None:
                e_val = res["energy_mj"]
                ratio_e = e_val / energy_2approx
                print(
                    f"{'  ' + name:.<28} {e_val:>14.1f} {e_val / n:>12.1f} {f'{ratio_e:.2f}× (+{(ratio_e - 1) * 100:.1f}%)':>14}",
                )

    # ── Improvement summary ───────────────────────────────────────────
    if makespan_2approx is not None:
        print(f"\n{'─' * 72}")
        print("  2-APPROX MAKESPAN COMPARED WITH BASELINES")
        print(f"{'─' * 72}")
        for name in ["Min-Min", "Max-Min", "Greedy Least-Loaded", "Random Assignment"]:
            res = baseline_results[name]
            if res["feasible"] and res["makespan"] > 0:
                change = (makespan_2approx - res["makespan"]) / res["makespan"] * 100
                word = "lower" if change < 0 else "higher"
                print(f"  vs {name:.<26} {abs(change):>6.1f}% {word}")

    # ── Deadline-Constrained Baselines & APR-Cyclic Evaluation ─────────
    print(f"\n{'=' * 72}")
    print("  PHYSICAL DEADLINE-CONSTRAINED BASELINES vs. APR-PACKING SCHEDULER")
    print(
        f"  (Enforces s_i >= r_i, f_i <= D_i, non-preemption, and Omega(t) <= {config.gateway.max_concurrent_demodulations})",
    )
    print(f"{'=' * 72}\n")

    # Run APR-accelerated cyclic scheduler
    t0 = time.time()
    cyclic_res = run_cyclic_hypercycle_scheduler(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        config=config,
        E_full=energies,
        check_invariants=True,
    )
    t_cyclic = time.time() - t0
    total_apr_skips = sum(
        c.get("apr_shortcircuits", 0) for c in cyclic_res.cycle_results
    )
    total_packing_runs = sum(c.get("packing_runs", 0) for c in cyclic_res.cycle_results)

    # Run 6 deadline baselines
    deadline_results = run_all_deadline_baselines(
        packets=packets,
        machines=machines,
        P_full=airtimes,
        H_ms=horizon_ms,
        max_demod=config.gateway.max_concurrent_demodulations,
        E_full=energies,
    )

    rt_header = f"{'Algorithm':<32} {'PDR':>8} {'Sched/Total':>13} {'Makespan':>10} {'Energy(mJ)':>12} {'Time (s)':>10}"
    print(rt_header)
    print("─" * len(rt_header))

    pdr_cyclic = 100.0 * len(cyclic_res.entries) / max(1, len(packets))
    energy_cyclic = cyclic_res.energy_stats.get("scheduled_energy_mj", 0.0)
    sched_cyclic_str = f"{len(cyclic_res.entries)}/{len(packets)}"
    print(
        f"{'★ APR-Packing (Ours Cyclic)':.<32} "
        f"{pdr_cyclic:>7.1f}% "
        f"{sched_cyclic_str:>13} "
        f"{cyclic_res.makespan_ms:>10} "
        f"{energy_cyclic:>12.1f} "
        f"{t_cyclic:>10.4f}",
    )

    for b_name, b_data in deadline_results.items():
        sched_b_str = f"{b_data['scheduled_count']}/{len(packets)}"
        print(
            f"{'  ' + b_name:.<32} "
            f"{b_data['pdr_pct']:>7.1f}% "
            f"{sched_b_str:>13} "
            f"{b_data['makespan_ms']:>10} "
            f"{b_data['energy_mj']:>12.1f} "
            f"{b_data['runtime_s']:>10.4f}",
        )

    print("\n  [Frame admission results]")
    print(
        f"  Admission attempts accepted with a constructive schedule: {total_apr_skips}",
    )
    print(
        f"  Packing algorithm invocations required:                       {total_packing_runs}",
    )

    # ── Save results to JSON ──────────────────────────────────────────
    output = {
        "instance": {"n": n, "m": m, "H_ms": horizon_ms},
        "algorithms": {},
    }
    output["instance"]["lower_bound_ms"] = lower_bound
    if ilp_opt:
        output["ilp_makespan_ms"] = ilp_opt
        output["ilp_proven_optimal"] = ilp_proven

    if makespan_2approx is not None:
        output["algorithms"]["2-Approx (Ours)"] = {
            "makespan_ms": makespan_2approx,
            "w_star": w_star,
            "time_s": round(t_2approx, 4),
            "ratio_to_ilp": round(makespan_2approx / ilp_opt, 4) if ilp_opt else None,
            "guarantee": "≤ 2.0",
        }

    for name, res in baseline_results.items():
        output["algorithms"][name] = {
            "makespan_ms": res["makespan"] if res["feasible"] else None,
            "time_s": round(res.get("time_s", 0), 4),
            "ratio_to_ilp": round(res["makespan"] / ilp_opt, 4)
            if (ilp_opt and res["feasible"])
            else None,
            "guarantee": "None",
        }
        if name == "Random Assignment" and res.get("random_makespans"):
            output["algorithms"][name]["avg_makespan_10seeds"] = round(
                sum(res["random_makespans"]) / len(res["random_makespans"]),
                1,
            )

    Path("output").mkdir(exist_ok=True)
    with Path("output/baseline_comparison.json").open( "w") as f:
        json.dump(output, f, indent=2)
    print("\n  Results saved to output/baseline_comparison.json")

    print(f"\n{'=' * 72}")
    print("  COMPARISON COMPLETE")
    print(f"{'=' * 72}\n")


if __name__ == "__main__":
    main()
