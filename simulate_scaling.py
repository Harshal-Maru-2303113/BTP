#!/usr/bin/env python3
"""Measure core machine-load approximation scaling on seeded airtime matrices."""

import argparse
import hashlib
import json
import math
import multiprocessing as mp
import os
import random
import statistics
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from approximation.binary_search import find_2approx_assignment
from approximation.graph_utils import compute_loads
from data_structures import INF
from lorawan_toa import compute_cost_matrix, compute_phy_payload_len, compute_toa_ms
from validator.bruteforce_comparator import theoretical_lower_bound

# LoRa airtime parameters. This stress model ignores duty cycle and regional
# payload limits (200 B is illegal at SF12 in EU868), so it is not EU868 compliant.
CHANNELS = list(range(8))
SPREADING_FACTORS = [7, 8, 9, 10, 11, 12]
PAYLOAD_SIZES = [20, 50, 100, 200]
BANDWIDTH_HZ = 125000

# Precompute physical ToA table for fast instance construction
TOA_TABLE = {
    (L, sf): max(1, int(math.ceil(compute_toa_ms(compute_phy_payload_len(L), sf, BANDWIDTH_HZ))))
    for L in PAYLOAD_SIZES
    for sf in SPREADING_FACTORS
}

# Machine layout: 8 channels x 6 SFs = 48 machines
MACHINES = [(ch, sf) for ch in CHANNELS for sf in SPREADING_FACTORS]
NUM_MACHINES = len(MACHINES)


def generate_instance(n: int, seed: int) -> list[list[int]]:
    """Generate an n x m LoRaWAN ToA matrix P with realistic heterogeneous devices.

    Each device has:
      - Random application payload size from [20, 50, 100, 200] bytes
      - Path-loss-dependent minimum SF (devices further from gateway require higher SF)
    """
    rng = random.Random(seed)
    P = []
    for _ in range(n):
        L = rng.choice(PAYLOAD_SIZES)
        # Device link margin: closer nodes can reach SF7; edge nodes require SF9+
        min_sf = rng.choice([7, 7, 7, 8, 8, 9, 10])
        row = [
            TOA_TABLE[(L, sf)] if sf >= min_sf else INF
            for (ch, sf) in MACHINES
        ]
        P.append(row)
    return P


def evaluate_trial(args: tuple[int, int, int]) -> dict[str, Any]:
    """Measure one assignment on a seeded matrix."""
    n, seed, run_idx = args
    m = NUM_MACHINES
    P = generate_instance(n, seed)
    C = compute_cost_matrix(P, m)
    started = time.perf_counter()
    assignment, w_star = find_2approx_assignment(n, m, P, C, 1.0 + 1.0 / m)
    runtime = time.perf_counter() - started
    if assignment is None:
        message = f"No assignment for generated feasible instance with {n=} and {seed=}"
        raise RuntimeError(message)
    makespan = max(compute_loads(n, m, P, assignment))
    lower_bound = max(w_star, theoretical_lower_bound(n, m, P))
    return {
        "n": n,
        "run_idx": run_idx,
        "seed": seed,
        "w_star": w_star,
        "lower_bound": lower_bound,
        "makespan": makespan,
        "ratio": makespan / lower_bound,
        "runtime": runtime,
    }


def _write_checkpoint(path: Path, data: dict[str, Any]) -> None:
    """Publish a completed JSON document without truncating the previous checkpoint."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / "checkpoint.json"
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(data, file, indent=2)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)


def _study_fingerprint() -> str:
    """Identify the instance generator, airtime model, solver and measured bounds."""
    root = Path(__file__).resolve().parent
    sources = [
        Path(__file__), root / "lorawan_toa.py", root / "data_structures.py",
        root / "validator/bruteforce_comparator.py", root / "validator/invariant_checker.py",
        *sorted((root / "approximation").glob("*.py")),
    ]
    digest = hashlib.sha256()
    for path in sources:
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def _valid_summary(entry: object, num_runs: int) -> bool:
    """Check finite, physically possible aggregates before reusing a packet size."""
    def finite(value: object) -> bool:
        return type(value) in (int, float) and abs(value) <= sys.float_info.max and math.isfinite(value)

    if not isinstance(entry, dict):
        return False
    w = entry.get("w_star_mean")
    lower = entry.get("lower_bound_mean")
    if not (finite(w) and finite(lower) and 0 < w <= lower):
        return False
    algorithms = entry.get("algorithms")
    if not isinstance(algorithms, dict) or set(algorithms) != {"2-Approximation"}:
        return False
    metrics = algorithms["2-Approximation"]
    if not isinstance(metrics, dict):
        return False
    for name in ("makespan", "ratio", "runtime"):
        stats = metrics.get(name)
        if not isinstance(stats, dict) or not all(finite(stats.get(k)) for k in ("min", "mean", "max", "std")):
            return False
        lo, mean, hi, std = (stats[k] for k in ("min", "mean", "max", "std"))
        if not (0 <= lo <= mean <= hi and std >= 0):
            return False
        if num_runs == 1 and (lo != hi or std != 0):
            return False
        # Population variance cannot exceed (range / 2) squared.
        if std > (hi - lo) / 2 and not math.isclose(std, (hi - lo) / 2):
            return False
    # makespan / bound is computed per trial. The ratio of means is a
    # bound-weighted average of the individual ratios.
    ratio = metrics["ratio"]
    weighted = metrics["makespan"]["mean"] / lower
    return (1 <= ratio["min"] <= ratio["max"] <= 2
            and (ratio["min"] <= weighted or math.isclose(ratio["min"], weighted))
            and (weighted <= ratio["max"] or math.isclose(weighted, ratio["max"])))


def run_simulations(
    n_values: list[int],
    num_runs: int = 10,
    num_workers: int = 8,
    base_seed: int = 2026,
    out_file: str | None = "output/large_scale_simulation.json",
) -> dict[str, Any]:
    """Run the complete simulation suite across all n values with multiprocessing,
    checkpointing results incrementally to out_file after each n.
    """
    if not n_values or min(n_values) < 1 or num_runs < 1 or num_workers < 1:
        raise ValueError("Packet counts, runs and workers must be positive")
    print(f"Core assignment scaling over {len(n_values)} packet counts, {num_runs} trials each")

    aggregated_data: dict[str, Any] = {
        "study": "core-assignment-v1",
        "implementation_sha256": _study_fingerprint(),
        "n_values": n_values,
        "num_runs": num_runs,
        "num_machines": NUM_MACHINES,
        "base_seed": base_seed,
        "results": {},
    }

    path = Path(out_file) if out_file else None
    if path is not None and path.exists():
        try:
            with path.open() as file:
                existing = json.load(file)
        except (ValueError, OSError) as exc:
            print(f"Cannot resume checkpoint {path}: {exc}", file=sys.stderr)
        else:
            if (
                isinstance(existing, dict)
                and isinstance(existing.get("results"), dict)
                and all(existing.get(key) == aggregated_data[key]
                        for key in ("study", "implementation_sha256", "base_seed", "num_runs", "num_machines"))
            ):
                for n in n_values:
                    entry = existing["results"].get(str(n))
                    if _valid_summary(entry, num_runs):
                        aggregated_data["results"][str(n)] = entry
                print(f"  [Resume] Loaded {len(aggregated_data['results'])} checkpoints from {path}")
                if len(aggregated_data["results"]) == len(set(n_values)) and existing != aggregated_data:
                    _write_checkpoint(path, aggregated_data)
            else:
                print(f"Checkpoint settings or schema differ; recomputing {path}", file=sys.stderr)

    ctx = mp.get_context()

    for n in n_values:
        if str(n) in aggregated_data["results"]:
            print(f"  [Cached] Skipping n = {n:>5} (already in checkpoint)")
            continue

        t_start_n = time.perf_counter()
        print(f"\n>>> Simulating n = {n:>5} ({num_runs} runs)...", flush=True)

        tasks = [
            (n, base_seed + run_idx * 1000 + n, run_idx)
            for run_idx in range(num_runs)
        ]

        if num_workers > 1:
            with ctx.Pool(processes=min(num_workers, num_runs)) as pool:
                run_outputs = pool.map(evaluate_trial, tasks)
        else:
            run_outputs = [evaluate_trial(task) for task in tasks]

        # Aggregate statistics for this n
        n_summary = {
            "w_star_mean": float(sum(r["w_star"] for r in run_outputs) / num_runs),
            "lower_bound_mean": float(sum(r["lower_bound"] for r in run_outputs) / num_runs),
            "algorithms": {},
        }

        metrics = {}
        for metric in ("makespan", "ratio", "runtime"):
            values = [row[metric] for row in run_outputs]
            metrics[metric] = {
                "mean": statistics.mean(values),
                "std": statistics.pstdev(values),
                "min": min(values),
                "max": max(values),
            }
        n_summary["algorithms"]["2-Approximation"] = metrics

        aggregated_data["results"][str(n)] = n_summary
        elapsed_n = time.perf_counter() - t_start_n

        # Incremental save to prevent loss on interrupt
        if path is not None:
            _write_checkpoint(path, aggregated_data)

        print(f"    Completed in {elapsed_n:.1f}s | Mean maximum machine load: {metrics['makespan']['mean']:.1f} ms")

    return aggregated_data


def main():
    parser = argparse.ArgumentParser(description="Large-Scale LoRaWAN Scheduling Simulation")
    parser.add_argument("--runs", "-r", type=int, default=10, help="Number of repetitions per n")
    parser.add_argument("--workers", "-w", type=int, default=12, help="Number of CPU worker processes")
    parser.add_argument("--out", "-o", default="output/large_scale_simulation.json", help="Output JSON path")
    parser.add_argument("--seed", type=int, default=2026, help="Base seed for reproducible trials")
    parser.add_argument("--sizes", type=int, nargs="+", default=[
        100, 250, 500, 750, 1000, 1500, 2000, 2500,
        3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000,
    ], help="Packet counts to simulate")
    args = parser.parse_args()

    total_start = time.time()
    run_simulations(
        n_values=args.sizes,
        num_runs=args.runs,
        num_workers=args.workers,
        base_seed=args.seed,
        out_file=args.out,
    )

    total_time = time.time() - total_start
    print("\n" + "=" * 76)
    print(f"  SIMULATION COMPLETED in {total_time / 60:.2f} minutes")
    print(f"  Aggregated results saved to: {args.out}")
    print("=" * 76)


if __name__ == "__main__":
    main()
