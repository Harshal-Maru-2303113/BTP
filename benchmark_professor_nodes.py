"""Run the 100-500-node sweep. Reserve multicast ACK time from bitmap size."""

import csv
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from multiprocessing import get_context
from pathlib import Path
from statistics import median

import matplotlib.pyplot as plt

from professor_baseline import generate_streams, multicast_ack_seconds, simulate_frames

NODES = (100, 200, 300, 400, 500)
SEEDS = (17, 31, 42, 59, 73)
FRAMES = 100


def run_case(
    case: tuple[int, int], rho: float=0, receivers: int=8,
) -> dict[str, int | float | None]:
    """Measure admission and delivery for one node count and seed."""
    nodes, seed = case
    ack = multicast_ack_seconds(nodes)
    streams = generate_streams(nodes, seed, rho)
    r = simulate_frames(streams, ack, receivers, FRAMES, 0.2, seed, 5)
    if r["released"] != r["scheduled"] + r["missed"] + r["pending_at_end"]:
        msg = "Released packet counts do not balance"
        raise ValueError(msg)
    if r["scheduled"] != r["delivered"] + r["unrecovered_transmission_losses"]:
        msg = "Scheduled packet counts do not balance"
        raise ValueError(msg)
    return {
        "nodes": nodes,
        "seed": seed,
        "frames": FRAMES,
        "alpha": 0.2,
        "rho": rho,
        "receivers": receivers,
        "ack_s": ack,
        "retx_s": 5,
        "tdma_s": r["tdma_s"],
        "released": r["released"],
        "scheduled": r["scheduled"],
        "delivered": r["delivered"],
        "pending": r["pending_at_end"],
        "unscheduled_expired": r["missed"],
        "retry_delivered": r["retry_delivered"],
        "offered_pct": 100 * r["offered_utilization_hyperperiod"],
        "occupied_pct": 100 * r["actual_tdma_utilization"],
        "delivery_pct": 100 * r["delivered"] / r["released"],
        "energy_j": r["radio_energy"]["total_j"],
        "j_per_delivered": r["radio_energy"]["joules_per_delivered"],
    }


def main() -> None:
    """Run the node-count sweep and plot the distribution across seeds."""
    with ProcessPoolExecutor(max_workers=4, mp_context=get_context("fork")) as pool:
        rows = list(pool.map(run_case, product(NODES, SEEDS)))
    output = Path("output")
    output.mkdir(exist_ok=True)
    with (output / "professor_node_sweep.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    fig, axes = plt.subplots(2, 2, figsize=(8, 6), constrained_layout=True)
    for ax, (key, label) in zip(
        axes.flat,
        (
            ("offered_pct", "Offered utilization (%)"),
            ("occupied_pct", "Occupied TDMA seconds (%)"),
            ("delivery_pct", "Delivered / released (%)"),
            ("j_per_delivered", "Radio energy per delivery (J)"),
        ),
        strict=True,
    ):
        samples = [[r[key] for r in rows if r["nodes"] == n] for n in NODES]
        ax.fill_between(
            NODES, list(map(min, samples)), list(map(max, samples)), alpha=0.2,
        )
        ax.plot(NODES, list(map(median, samples)), marker="o")
        ax.set(xlabel="Number of nodes", ylabel=label, xticks=NODES)
        ax.grid(axis="y", alpha=0.25)
    fig.suptitle("100 frames · 20% interference · median and range across five seeds")
    fig.savefig(output / "professor_node_sweep.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
