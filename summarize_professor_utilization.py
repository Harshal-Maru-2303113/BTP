"""Post-stratify the primary node sweep by offered load, without resampling cases."""

import csv
from pathlib import Path
from statistics import median

from benchmark_professor_nodes import NODES, SEEDS

BANDS = ("Below low (<10%)", "Low (10–30%)", "Medium (>30–60%)", "High (>60%)")


LOW_MAX, MEDIUM_MAX, HIGH_MAX = 10, 30, 60


def band_for(offered_pct: float) -> str:
    """Classify the offered utilization percentage."""
    if offered_pct < LOW_MAX:
        return BANDS[0]
    if offered_pct <= MEDIUM_MAX:
        return BANDS[1]
    if offered_pct <= HIGH_MAX:
        return BANDS[2]
    return BANDS[3]


def main() -> None:
    """Summarize the node sweep by offered utilization."""
    output = Path("output")
    with (output / "professor_node_sweep.csv").open(newline="") as source:
        rows = list(csv.DictReader(source))
    with (output / "professor_hyperperiod.csv").open(newline="") as source:
        for row in csv.DictReader(source):
            if row["profile"] == "unrestricted":
                rows.append({
                    **row,
                    "unscheduled_expired": row["expired"],
                    "occupied_pct": row["occupancy_pct"],
                    "delivery_pct": row["delivered_pct"],
                })
    expected = {(n, s) for n in (*NODES, 750, 1000) for s in SEEDS}
    observed = {(int(r["nodes"]), int(r["seed"])) for r in rows}
    if observed != expected or len(rows) != len(expected):
        msg = "Expected one unrestricted case per node count and seed"
        raise ValueError(msg)
    summary = []
    for band in BANDS:
        cases = [r for r in rows if band_for(float(r["offered_pct"])) == band]
        clear = sum(int(r["unscheduled_expired"]) == 0 for r in cases)
        row = {
            "offered_load_band": band,
            "cases": len(cases),
            "cases_without_expired_uplinks": clear,
            "observed_schedulability_pct": 100 * clear / len(cases) if cases else None,
            "unscheduled_expired": sum(int(r["unscheduled_expired"]) for r in cases)
            if cases
            else None,
        }
        for key in (
            "offered_pct",
            "occupied_pct",
            "delivery_pct",
            "energy_j",
            "j_per_delivered",
        ):
            row["median_" + key] = (
                median(float(r[key]) for r in cases) if cases else None
            )
        summary.append(row)
    with (output / "professor_utilization_bands.csv").open("w", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=summary[0])
        writer.writeheader()
        writer.writerows(summary)


if __name__ == "__main__":
    main()
