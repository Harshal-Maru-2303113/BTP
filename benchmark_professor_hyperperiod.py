"""Full-period and unrestricted-period experiments using the existing scheduler."""

import argparse
import csv
import fcntl
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import product
from math import isclose, isfinite, lcm
from multiprocessing import get_context
from pathlib import Path
from tempfile import NamedTemporaryFile

from benchmark_professor_nodes import SEEDS
from professor_baseline import generate_streams, multicast_ack_seconds, simulate_frames
from summarize_professor_utilization import band_for

INT_FIELDS = (
    "hyperperiod_s",
    "frames",
    "ack_bytes",
    "ack_s",
    "tdma_s",
    "released",
    "scheduled",
    "expired",
    "pending",
    "first_failed",
    "retry_delivered",
    "delivered",
    "fault_slots",
)
FLOAT_FIELDS = ("offered_pct", "occupancy_pct", "delivered_pct", "energy_j", "j_per_delivered")
FIELDS = ("profile", "nodes", "seed", *INT_FIELDS, *FLOAT_FIELDS, "band", "model_sha256", "row_sha256")


def model_fingerprint() -> str:
    """Bind new checkpoints to the study code, scheduling model, Python version and effective config file."""
    root = Path(__file__).resolve().parent
    sources = [
        Path("config.json"),
        Path(__file__),
        *(
            root / name
            for name in (
                "professor_baseline.py",
                "benchmark_professor_nodes.py",
                "summarize_professor_utilization.py",
                "data_structures.py",
                "config_loader.py",
                "packet_generator.py",
                "lorawan_toa.py",
                "segment_tree.py",
                "validator/invariant_checker.py",
            )
        ),
        *sorted((root / "scheduler").glob("*.py")),
        *sorted((root / "approximation").glob("*.py")),
    ]
    digests = [(p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for p in sources]
    return hashlib.sha256(json.dumps([list(sys.version_info[:3]), digests]).encode()).hexdigest()


def row_checksum(row: dict) -> str:
    """Detect edits to any serialized case field, including independent measurements."""
    values = [str(row[key]) for key in FIELDS if key != "row_sha256"]
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def read_checkpoint(path: Path, cases: list, fingerprint: str) -> dict:
    """Validate every stored case before it can be skipped or extended."""
    rows = {}
    with path.open(newline="") as file:
        reader = csv.DictReader(file)
        if len(reader.fieldnames or ()) != len(FIELDS) or set(reader.fieldnames or ()) != set(FIELDS):
            raise ValueError(
                "Checkpoint schema requires all measured fields and provenance; use a fresh output for legacy data",
            )
        for line, row in enumerate(reader, 2):
            try:
                if None in row or not all(row.values()):
                    raise ValueError("missing or extra values")
                if row["row_sha256"] != row_checksum(row):
                    raise ValueError("case measurement checksum mismatch")
                if row["model_sha256"] != fingerprint:
                    raise ValueError("model/config fingerprint mismatch")
                profile, nodes, seed = key = (row["profile"], int(row["nodes"]), int(row["seed"]))
                if key not in cases or key in rows:
                    raise ValueError("duplicate or unexpected case")
                counts = {name: int(row[name]) for name in INT_FIELDS}
                metrics = {name: float(row[name]) for name in FLOAT_FIELDS}
                if min(counts.values()) < 0 or not all(isfinite(v) and v >= 0 for v in metrics.values()):
                    raise ValueError("negative or non-finite measurement")
                exact = profile == "full_grid"
                streams = generate_streams(nodes, seed, 0, full_period_grid=exact)
                hyperperiod = lcm(*(s.period_s for s in streams))
                frames = hyperperiod // 100 if exact else 100
                ack = multicast_ack_seconds(nodes)
                tdma = 100 - 2 - ack - 5
                released = sum((100 * frames - 1) // stream.period_s + 1 for stream in streams)
                expected = dict(
                    hyperperiod_s=hyperperiod,
                    frames=frames,
                    ack_bytes=(nodes + 7) // 8,
                    ack_s=ack,
                    tdma_s=tdma,
                    released=released,
                    fault_slots=round(frames * tdma / 5),
                )
                if any(counts[k] != v for k, v in expected.items()):
                    raise ValueError("workload, horizon or reservations disagree with the source")
                scheduled, delivered = counts["scheduled"], counts["delivered"]
                if (
                    released != scheduled + counts["expired"] + counts["pending"]
                    or delivered != scheduled - counts["first_failed"] + counts["retry_delivered"]
                    or not 0 <= counts["retry_delivered"] <= counts["first_failed"] <= scheduled
                    or (exact and counts["pending"])
                ):
                    raise ValueError("packet conservation failed")
                if (
                    delivered == 0
                    or not isclose(metrics["delivered_pct"], 100 * delivered / released)
                    or not isclose(metrics["j_per_delivered"], metrics["energy_j"] / delivered)
                    or metrics["occupancy_pct"] > 100
                    or row["band"] != band_for(metrics["offered_pct"])
                ):
                    raise ValueError("inconsistent delivery, energy, occupancy or utilization metrics")
            except ValueError as exc:
                msg = f"Invalid checkpoint row {line}: {exc}"
                raise ValueError(msg) from exc
            rows[key] = row
    return rows


def save_checkpoint(path: Path, rows: dict) -> None:
    """Replace the small case table only after a whole result has been serialized."""
    with NamedTemporaryFile("w", newline="", dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows.values())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def run(case: tuple[str, int, int]) -> dict[str, str | int | float | None]:
    """Simulate one workload profile over its observation horizon."""
    profile, nodes, seed = case
    exact = profile == "full_grid"
    streams = generate_streams(nodes, seed, 0, full_period_grid=exact)
    horizon = lcm(*(s.period_s for s in streams))
    frames = horizon // 100 if exact else 100
    ack = multicast_ack_seconds(nodes)
    r = simulate_frames(streams, ack, 8, frames, 0.2, seed, 5)
    if r["released"] != r["scheduled"] + r["missed"] + r["pending_at_end"]:
        msg = "Released packet counts do not balance"
        raise ValueError(msg)
    if r["scheduled"] != r["delivered"] + r["unrecovered_transmission_losses"]:
        msg = "Scheduled packet counts do not balance"
        raise ValueError(msg)
    if exact:
        if not (r["observation_s"] == horizon and r["pending_at_end"] == 0):
            msg = "Exact observation window ended with unfinished work"
            raise ValueError(msg)
        if r["released"] != sum(horizon // s.period_s for s in streams):
            msg = "Full-hyperperiod release count differs from theoretical demand"
            raise ValueError(msg)
    load = 100 * r["offered_utilization_hyperperiod"]
    return {
        "profile": profile,
        "nodes": nodes,
        "seed": seed,
        "hyperperiod_s": horizon,
        "frames": frames,
        "ack_bytes": (nodes + 7) // 8,
        "ack_s": ack,
        "tdma_s": r["tdma_s"],
        "offered_pct": load,
        "band": band_for(load),
        "released": r["released"],
        "scheduled": r["scheduled"],
        "expired": r["missed"],
        "pending": r["pending_at_end"],
        "first_failed": r["first_attempt_failed"],
        "retry_delivered": r["retry_delivered"],
        "delivered": r["delivered"],
        "fault_slots": r["interference_slots"],
        "occupancy_pct": 100 * r["actual_tdma_utilization"],
        "delivered_pct": 100 * r["delivered"] / r["released"],
        "energy_j": r["radio_energy"]["total_j"],
        "j_per_delivered": r["radio_energy"]["joules_per_delivered"],
    }


def main() -> None:
    """Execute the selected hyperperiod cases and record each completed run."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip completed cases in the existing CSV for this study",
    )
    parser.add_argument("--output", type=Path, default=Path("output/professor_hyperperiod.csv"))
    args = parser.parse_args()
    cases = list(product(("full_grid",), (100, 250, 500, 750, 1000), SEEDS))
    cases.extend(product(("unrestricted",), (750, 1000), SEEDS))
    path = args.output
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(path.suffix + ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        fingerprint = model_fingerprint()
        rows = read_checkpoint(path, cases, fingerprint) if args.resume and path.exists() else {}
        missing = [case for case in cases if case not in rows]
        if not missing:
            print("All study cases are present.")
            return
        with ProcessPoolExecutor(max_workers=5, mp_context=get_context("fork")) as pool:
            jobs = {pool.submit(run, case): case for case in missing}
            for job in as_completed(jobs):
                row = job.result()
                row["model_sha256"] = fingerprint
                row["row_sha256"] = row_checksum(row)
                rows[jobs[job]] = row
                save_checkpoint(path, rows)
                print(*jobs[job], flush=True)


if __name__ == "__main__":
    main()
