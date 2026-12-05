"""Replay the Section 8 experiments and compare their measurements with the report CSVs."""

import argparse
import csv
import math
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from benchmark_deadline_stress import SEEDS as SCHEDULER_SEEDS
from benchmark_deadline_stress import compare
from benchmark_professor_faults import SEEDS as FRAME_SEEDS
from benchmark_professor_faults import run_seed


def replay_schedulers(task):
    scenario, count, seed = task
    priority = scenario == "alarm_groups"
    rows = compare((scenario, seed, 180, None, count // 10), priority_control=priority)
    for row in rows:
        row["suite"] = "priority" if priority else "scaling"
    return rows


def verify(rows, filename, keys, quick_filter=None):
    with (Path("output") / filename).open(newline="") as source:
        saved = [row for row in csv.DictReader(source) if quick_filter is None or quick_filter(row)]

    def key(row):
        return tuple(str(row[k]) for k in keys)

    expected = {key(row): row for row in saved}
    if len(expected) != len(saved):
        raise ValueError(f"{filename} contains duplicate trial IDs")

    for row in rows:
        trial = key(row)
        if trial not in expected:
            raise ValueError(f"{filename}: unexpected trial {trial}")
        reference = expected.pop(trial)
        if row.keys() != reference.keys():
            raise ValueError(f"{filename}: different columns for {trial}")
        for field, value in row.items():
            if field in {"cpu_s", "wall_s"}:
                continue
            if isinstance(value, float):
                matches = math.isclose(value, float(reference[field]), rel_tol=1e-9, abs_tol=1e-8)
            else:
                matches = ("" if value is None else str(value)) == reference[field]
            if not matches:
                raise ValueError(f"{trial} {field}: measured {value}, expected {reference[field]}")
    if expected:
        raise ValueError(f"{filename}: missing trial {next(iter(expected))}")
    print(f"{filename}: matched {len(saved)} rows", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Replay all 60 scheduling and 20 frame runs")
    parser.add_argument("--workers", type=int, default=1, help="Parallel scheduling workloads (default 1)")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")

    cases = [("alarm_groups", 1000, 17)]
    frame_seeds = (17,)
    schedule_filter = frame_filter = None
    if args.full:
        cases = [(scenario, count, seed)
                 for scenario, counts in (("alarm_groups", (1000, 5000, 10000, 20000, 50000)),
                                          ("large_payload", (50000,)))
                 for count in counts for seed in SCHEDULER_SEEDS]
        frame_seeds = FRAME_SEEDS
    else:
        def schedule_filter(row):
            return (row["scenario"], row["offered"], row["seed"]) == ("alarm_groups", "1000", "17")

        def frame_filter(row):
            return row["seed"] == "17"

    if args.workers == 1:
        groups = [replay_schedulers(case) for case in cases]
    else:
        with ProcessPoolExecutor(args.workers, mp_context=multiprocessing.get_context("fork")) as pool:
            groups = list(pool.map(replay_schedulers, cases))
    verify((row for group in groups for row in group), "report_experiment_results.csv",
           ("scenario", "offered", "seed", "algorithm"), schedule_filter)
    verify((row for seed in frame_seeds for row in run_seed(seed)), "report_interference_results.csv",
           ("seed", "alpha"), frame_filter)


if __name__ == "__main__":
    main()
