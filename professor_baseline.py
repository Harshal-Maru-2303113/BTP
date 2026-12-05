"""Simulate consecutive frames of the professor's periodic workload with optional TDMA interference."""

import argparse
import json
import random
from dataclasses import dataclass
from fractions import Fraction
from math import lcm
from typing import Any

from config_loader import EnergyConfig, load_config
from data_structures import INF, Packet
from packet_generator import create_machines
from scheduler.lorawan_scheduler import lorawan_hypercycle_scheduler

SLOT_SECONDS = {7: 1, 8: 1, 9: 1, 10: 2, 11: 2, 12: 4}


@dataclass(frozen=True)
class Stream:
    """Periodic uplink stream with a minimum spreading factor."""

    minimum_sf: int
    period_s: int


FULL_PERIOD_GRID = (100, 200, 400, 500, 1000)


def multicast_ack_seconds(nodes: int) -> int:
    """Whole-second bitmap reservation calibrated to 13 bytes in 2 s at fixed SF4."""
    if nodes < 1:
        msg = "Require a positive node count"
        raise ValueError(msg)
    bitmap_bytes = (nodes + 7) // 8
    return (2 * bitmap_bytes + 12) // 13


def generate_streams(nodes: int, seed: int, rho: float, *, full_period_grid: bool=False) -> list[Stream]:
    """Sample periodic streams with a legal 100-second anchor."""
    if nodes < 1 or not -1 <= rho <= 1:
        msg = "Require positive node count and rho in [-1, 1]"
        raise ValueError(msg)
    rng = random.Random(seed)
    # Condition the population on having a legal 100 s anchor after shifting.
    while True:
        population = []
        for _ in range(nodes):
            sf = rng.randint(7, 12)
            floor = 100 * SLOT_SECONDS[sf]
            if full_period_grid:
                period = rng.choice([p for p in FULL_PERIOD_GRID if p >= floor])
            else:
                period = rng.randint(floor, 1000)
            if rng.random() < abs(rho):
                sf = min(12, max(7, sf + (1 if rho > 0 else -1)))
            population.append(Stream(sf, max(period, 100 * SLOT_SECONDS[sf])))
        eligible = [i for i, stream in enumerate(population) if SLOT_SECONDS[stream.minimum_sf] == 1]
        if eligible:
            anchor = rng.choice(eligible)
            population[anchor] = Stream(population[anchor].minimum_sf, 100)
            return population


def inspect_frame(streams: list[Stream], ack_seconds: int, receivers: int) -> dict[str, Any]:
    """Simulate a single frame for the supplied streams."""
    return simulate_frames(streams, ack_seconds, receivers, 1)


def interference_bursts(start: int, length: int, occupied: int, rng: random.Random) -> list[tuple[int, int]]:
    """Place disjoint 1/2/4-second bursts, shared by all 48 channel/SF pairs."""
    durations = []
    remaining = occupied
    while remaining:
        duration = rng.choice([d for d in (1, 2, 4) if d <= remaining])
        durations.append(duration)
        remaining -= duration
    # Uniformly distribute idle slots before, between and after the bursts.
    idle = length - occupied
    dividers = sorted(rng.sample(range(idle + len(durations)), len(durations)))
    bursts = []
    elapsed = 0
    for index, (divider, duration) in enumerate(zip(dividers, durations, strict=True)):
        begin = start + elapsed + divider - index
        bursts.append((begin, begin + duration))
        elapsed += duration
    return bursts


def schedule_retries(failed: list[dict[str, int]], streams: list[Stream], start: int, end: int, receivers: int) -> list[dict[str, int]]:
    """Retry by deadline on the original pair with ideal ACK reception.

    The node bitmap describes its latest first attempt. With implicit
    deadlines an earlier release expires by the next release, so at most
    the latest transmitted release per node can still retry at ACK time.
    """
    pair_free = {}
    loads = [0] * (end - start)
    recovered = []
    for entry in sorted(
        failed, key=lambda e: (e["deadline_s"], e["node"], e["release_s"]),
    ):
        node = entry["node"]
        duration = entry["end_s"] - entry["start_s"]
        if 2 * duration * 100 > streams[node].period_s:
            continue
        pair = (entry["channel"], entry["sf"])
        # Reserve one second on this pair for DIFS/backoff before each attempt.
        earliest = pair_free.get(pair, start) + 1
        latest = min(entry["deadline_s"], end) - duration
        for begin in range(earliest, latest + 1):
            slots = range(begin - start, begin - start + duration)
            if any(loads[i] >= receivers for i in slots):
                continue
            for i in slots:
                loads[i] += 1
            finish = begin + duration
            pair_free[pair] = finish
            recovered.append(
                {
                    "node": node,
                    "release_s": entry["release_s"],
                    "start_s": begin,
                    "end_s": finish,
                    "channel": pair[0],
                    "sf": pair[1],
                },
            )
            break
    return recovered


def radio_energy(config: EnergyConfig, nodes: int, frames: int, entries: list[dict[str, int]], retries: list[dict[str, int]], ack_seconds: int, delivered: int) -> dict[str, Any]:
    """End-device radio model: full TX slots, all beacons, ACK for sending nodes only."""
    first_tx = sum(e["end_s"] - e["start_s"] for e in entries)
    retry_tx = sum(e["end_s"] - e["start_s"] for e in retries)
    ack_listens = {(e["node"], e["start_s"] // 100) for e in entries}
    durations = {
        "first_tx": first_tx,
        "retry_tx": retry_tx,
        "beacon_rx": nodes * frames * 2,
        "ack_rx": len(ack_listens) * ack_seconds,
        "backoff_standby": len(retries),
    }
    durations["sleep"] = nodes * frames * 100 - sum(durations.values())
    currents = {
        "first_tx": config.i_tx_a,
        "retry_tx": config.i_tx_a,
        "beacon_rx": config.i_rx_a,
        "ack_rx": config.i_rx_a,
        "backoff_standby": config.i_stby_a,
        "sleep": config.i_sleep_a,
    }
    energy = {
        state: seconds * currents[state] * config.supply_voltage_v
        for state, seconds in durations.items()
    }
    total = sum(energy.values())
    return {
        "state_seconds": durations,
        "state_joules": energy,
        "total_j": total,
        "joules_per_delivered": total / delivered if delivered else None,
    }


def simulate_frames(
    streams: list[Stream], ack_seconds: int, receivers: int, frames: int, alpha: float=0, fault_seed: int=42, retx_seconds: int=5,
) -> dict[str, Any]:
    """Schedule consecutive frames and account for deliveries, faults and energy."""
    if retx_seconds not in (0, 5, 10, 15) or (ack_seconds == 0) != (retx_seconds == 0):
        msg = (
            "Use zero ACK and retry together, or ACK with 5/10/15 seconds of retry time"
        )
        raise ValueError(msg)
    tdma_s = 100 - 2 - ack_seconds - retx_seconds
    if not streams or tdma_s <= 0 or ack_seconds < 0 or receivers < 1 or frames < 1:
        msg = "Require streams, positive ACK, TDMA, frame and receiver counts"
        raise ValueError(msg)
    if not 0 <= alpha <= 1:
        msg = "Fault ratio alpha must be between zero and one"
        raise ValueError(msg)
    fault_rng = random.Random(fault_seed)
    slots_per_frame = Fraction(str(alpha)) * tdma_s
    cfg = load_config()
    cfg.network.num_channels = 8
    cfg.network.spreading_factors = list(SLOT_SECONDS)
    machines = create_machines(cfg)
    durations = [
        [
            1000 * SLOT_SECONDS[m.sf]
            if m.sf >= stream.minimum_sf and 100 * SLOT_SECONDS[m.sf] <= stream.period_s
            else INF
            for m in machines
        ]
        for stream in streams
    ]
    pending = {}
    entries = []
    summaries = []
    retries = []
    total_released = total_missed = total_occupied = 0
    for frame in range(frames):
        frame_start = frame * 100
        frame_end = frame_start + 100
        tdma_start = frame_start + 2
        tdma_end = tdma_start + tdma_s
        # Cumulative rounding keeps the window-wide budget within half a slot.
        fault_count = round((frame + 1) * slots_per_frame) - round(
            frame * slots_per_frame,
        )
        bursts = interference_bursts(tdma_start, tdma_s, fault_count, fault_rng)
        interfered = {t for begin, end in bursts for t in range(begin, end)}
        failed = []
        released = 0
        for node, stream in enumerate(streams):
            period = stream.period_s
            first_release = ((frame_start + period - 1) // period) * period
            for release in range(first_release, frame_end, period):
                pending[node, release] = release + period
                released += 1

        keys = []
        packets = []
        rows = []
        for (node, release), deadline in pending.items():
            if release >= tdma_end or deadline <= tdma_start:
                continue
            packets.append(
                Packet(
                    len(keys),
                    1000 * max(0, release - tdma_start),
                    1000 * (deadline - tdma_start),
                    1,
                    0,
                    node,
                    1000 * streams[node].period_s,
                ),
            )
            rows.append(durations[node])
            keys.append((node, release))
        schedule = lorawan_hypercycle_scheduler(
            packets,
            machines,
            rows,
            tdma_s * 1000,
            receivers,
            check_invariants=True,
            enable_energy_opt=False,
        )
        occupied = set()
        for e in schedule.entries:
            if e.start_time % 1000 or e.finish_time % 1000:
                msg = "Expected whole-second uplink slots"
                raise ValueError(msg)
            node, release = keys[e.packet_id]
            deadline = pending.pop((node, release))
            start = tdma_start + e.start_time // 1000
            end = tdma_start + e.finish_time // 1000
            occupied.update(range(start, end))
            success = interfered.isdisjoint(range(start, end))
            entries.append(
                {
                    "node": node,
                    "release_s": release,
                    "deadline_s": deadline,
                    "start_s": start,
                    "end_s": end,
                    "sf": e.sf,
                    "channel": e.channel,
                    "first_attempt_delivered": success,
                },
            )
            if not success:
                failed.append(entries[-1])
        recovered = schedule_retries(
            failed, streams, tdma_end + ack_seconds, frame_end, receivers,
        )
        retries.extend(recovered)
        expired = [key for key, deadline in pending.items() if deadline <= frame_end]
        for key in expired:
            del pending[key]
        total_released += released
        total_missed += len(expired)
        total_occupied += len(occupied)
        summaries.append(
            {
                "frame": frame,
                "released": released,
                "scheduled": len(schedule.entries),
                "first_attempt_failed": len(failed),
                "retry_delivered": len(recovered),
                "interference_bursts_s": bursts,
                "interference_slots": fault_count,
                "missed": len(expired),
                "pending": len(pending),
                "occupied_slots": len(occupied),
            },
        )
    demand = sum(Fraction(SLOT_SECONDS[s.minimum_sf], s.period_s) for s in streams)
    failures = sum(frame["first_attempt_failed"] for frame in summaries)
    fault_slots = sum(frame["interference_slots"] for frame in summaries)
    delivered = len(entries) - failures + len(retries)
    energy = radio_energy(
        cfg.energy, len(streams), frames, entries, retries, ack_seconds, delivered,
    )
    return {
        "radio_energy": energy,
        "alpha": alpha,
        "fault_seed": fault_seed,
        "interference_slots": fault_slots,
        "realized_alpha": fault_slots / (frames * tdma_s),
        "first_attempt_failed": failures,
        "first_attempt_delivered": len(entries) - failures,
        "retry_schedule": retries,
        "retry_delivered": len(retries),
        "delivered": delivered,
        "unrecovered_transmission_losses": failures - len(retries),
        "nodes": len(streams),
        "hyperperiod_s": lcm(*(s.period_s for s in streams)),
        "observation_s": 100 * frames,
        "beacon_s": 2,
        "tdma_s": tdma_s,
        "ack_s": ack_seconds,
        "retx_s": retx_seconds,
        "offered_utilization_hyperperiod": float(demand * 100 / (8 * tdma_s)),
        "first_frame_scheduled": summaries[0]["scheduled"],
        "first_frame_occupied_slots": summaries[0]["occupied_slots"],
        "first_frame_tdma_utilization": summaries[0]["occupied_slots"] / tdma_s,
        "released": total_released,
        "scheduled": len(entries),
        "missed": total_missed,
        "pending_at_end": len(pending),
        "occupied_slots": total_occupied,
        "actual_tdma_utilization": total_occupied / (frames * tdma_s),
        "frame_results": summaries,
        "schedule": entries,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rho", type=float, default=0)
    parser.add_argument("--receivers", type=int, default=8)
    parser.add_argument(
        "--ack-seconds", type=int, help="Override bitmap-based ACK reservation",
    )
    horizon_options = parser.add_mutually_exclusive_group()
    horizon_options.add_argument(
        "--frames", type=int, default=1, help="Number of consecutive 100 s frames",
    )
    horizon_options.add_argument(
        "--full-hyperperiod",
        action="store_true",
        help="Simulate the LCM of the generated periods",
    )
    parser.add_argument(
        "--period-grid",
        choices=("unrestricted", "five-period"),
        default="unrestricted",
        help="Use integer periods 100 through 1000 by default",
    )
    parser.add_argument(
        "--describe-workload",
        action="store_true",
        help="Print exact hyperperiod and release count without expanding packets",
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=0,
        help="Fraction of TDMA seconds interfered on all 48 pairs",
    )
    parser.add_argument(
        "--fault-seed", type=int, default=42, help="Independent interference RNG seed",
    )
    parser.add_argument(
        "--retx-seconds",
        type=int,
        choices=(0, 5, 10, 15),
        default=5,
        help="Retry window; zero also disables multicast ACK",
    )
    args = parser.parse_args()
    if args.retx_seconds == 0 and args.ack_seconds is None:
        args.ack_seconds = 0

    streams = generate_streams(
        args.nodes,
        args.seed,
        args.rho,
        full_period_grid=args.period_grid == "five-period",
    )
    hyperperiod = lcm(*(s.period_s for s in streams))
    if args.describe_workload:
        print(
            json.dumps(
                {
                    "period_grid": args.period_grid,
                    "nodes": len(streams),
                    "hyperperiod_s": hyperperiod,
                    "frames_in_hyperperiod": hyperperiod // 100,
                    "releases_in_hyperperiod": sum(
                        hyperperiod // s.period_s for s in streams
                    ),
                },
                indent=2,
            ),
        )
        raise SystemExit(0)
    frames = hyperperiod // 100 if args.full_hyperperiod else args.frames
    result = simulate_frames(
        streams,
        multicast_ack_seconds(args.nodes)
        if args.ack_seconds is None
        else args.ack_seconds,
        args.receivers,
        frames,
        args.alpha,
        args.fault_seed,
        args.retx_seconds,
    )
    print(json.dumps(result, indent=2))
