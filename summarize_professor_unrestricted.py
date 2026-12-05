"""Combine the unrestricted-period primary sweep and larger populations.

Grouped by offered load.
"""

import csv
from fractions import Fraction
from math import lcm
from pathlib import Path
from statistics import median

from benchmark_professor_nodes import NODES, SEEDS
from professor_baseline import SLOT_SECONDS, generate_streams, multicast_ack_seconds
from summarize_professor_utilization import BANDS, band_for

OBSERVATION_SECONDS = 10_000
LOAD_TOLERANCE = 1e-10


def main() -> None:
    """Validate unrestricted workloads and summarize their measured performance."""
    output = Path("output")
    cases = {}
    for source in ("professor_node_sweep.csv", "professor_hyperperiod.csv"):
        with (output / source).open(newline="") as file:
            for r in csv.DictReader(file):
                if r.get("profile", "unrestricted") != "unrestricted":
                    continue
                nodes, seed = int(r["nodes"]), int(r["seed"])
                key = nodes, seed
                streams = generate_streams(nodes, seed, 0)
                horizon = lcm(*(s.period_s for s in streams))
                observed = 100 * int(r["frames"])
                released = sum(
                    (observed + s.period_s - 1) // s.period_s for s in streams
                )
                if not (key not in cases and released == int(r["released"])):
                    msg = "Duplicate case or incorrect release count"
                    raise ValueError(msg)
                if not (observed == OBSERVATION_SECONDS and observed < horizon):
                    msg = "Unexpected observation window"
                    raise ValueError(msg)
                if int(r["ack_s"]) != multicast_ack_seconds(nodes):
                    msg = "Incorrect multicast acknowledgment duration"
                    raise ValueError(msg)
                missed = int(r.get("expired", r.get("unscheduled_expired")))
                if released != int(r["scheduled"]) + missed + int(r["pending"]):
                    msg = "Released packet counts do not balance"
                    raise ValueError(msg)
                tdma_slots = (horizon // 100) * int(r["tdma_s"])
                minimum_airtime = sum(
                    (horizon // s.period_s) * SLOT_SECONDS[s.minimum_sf]
                    for s in streams
                )
                load_pct = float(Fraction(100 * minimum_airtime, 8 * tdma_slots))
                if not (abs(load_pct - float(r["offered_pct"])) < LOAD_TOLERANCE):
                    msg = "Offered utilization differs from calculated demand"
                    raise ValueError(msg)
                cases[key] = {
                    "nodes": nodes,
                    "seed": seed,
                    "hyperperiod_s": horizon,
                    "hyperperiod_tdma_slots": tdma_slots,
                    "min_sf_airtime_s": minimum_airtime,
                    "offered_pct": load_pct,
                    "target_fault_slots_over_h": round(Fraction(tdma_slots, 5)),
                    "observed_s": observed,
                    "released": released,
                    "expired": missed,
                    "full_period_scheduler_result": "failure witnessed"
                    if missed
                    else "undetermined",
                    "band": band_for(load_pct),
                    "delivered_pct": 100 * int(r["delivered"]) / released,
                    "occupied_pct": float(
                        r.get("occupied_pct", r.get("occupancy_pct")),
                    ),
                    "j_per_delivered": float(r["j_per_delivered"]),
                }
    if set(cases) != {(n, s) for n in (*NODES, 750, 1000) for s in SEEDS}:
        msg = "Incomplete set of node counts or seeds"
        raise ValueError(msg)
    rows = list(cases.values())
    with (output / "professor_unrestricted_cases.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    for band in BANDS:
        group = [row for row in rows if row["band"] == band]
        print(
            band,
            len(group),
            sum(row["expired"] > 0 for row in group),
            *(
                round(median(row[k] for row in group), 3)
                for k in ("occupied_pct", "delivered_pct", "j_per_delivered")
            ),
        )


if __name__ == "__main__":
    main()
