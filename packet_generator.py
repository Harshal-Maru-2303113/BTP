"""Packet and input generator.

Generates periodic traffic for the LoRaWAN hypercycle scheduler.
Each end-device is assigned a random (period, payload_size, priority) tuple,
and all instances within the hypercycle [0, H) are expanded.
"""

import random

from config_loader import SimConfig, milliseconds
from data_structures import Machine, Packet
from lorawan_toa import packet_toa_ms


def create_machines(config: SimConfig) -> list[Machine]:
    """Create m = N_ch × N_sf machines, one per (SF, channel) pair.

    Machine ordering: channel-major (all SFs for CH0, then CH1, …).
    """
    machines: list[Machine] = []
    mid = 0
    for ch in range(config.network.num_channels):
        for sf in config.network.spreading_factors:
            machines.append(Machine(id=mid, sf=sf, channel=ch))
            mid += 1
    return machines


def generate_packets(config: SimConfig, machines: list[Machine]) -> list[Packet]:
    """Generate all packet instances for one hypercycle [0, H).

    Workflow
    --------
    1. For each end-device, randomly pick (period, payload_size, priority).
    2. Verify the period divides H (common-horizon constraint). If the duty-cycle
       limit forbids that period even at the fastest SF, use the next legal one.
    3. Expand instances:  release = k * period, k = 0, 1, …, H/period − 1.
    4. Deadline: release + period ("period" mode) or
       release + slack_factor x min feasible ToA ("slack" mode). Clamp to H.
    """
    rng = random.Random(config.traffic.seed)
    horizon_ms = config.network.hypercycle_duration_ms

    periods_ms = [milliseconds(p) for p in config.traffic.periods_s]
    # Filter to periods dividing the configured horizon
    eligible_periods = [p for p in periods_ms if horizon_ms % p == 0]
    if not eligible_periods:
        msg = (
            f"No period in {periods_ms} divides H = {horizon_ms} ms. "
            "Adjust periods_s or hypercycle_duration_s in config."
        )
        raise ValueError(
            msg,
        )

    packets: list[Packet] = []
    pid = 0

    for dev in range(config.traffic.num_end_devices):
        period = rng.choice(eligible_periods)
        payload = rng.choice(config.traffic.payload_sizes_bytes)
        lo, hi = config.traffic.priority_range
        priority = round(rng.uniform(lo, hi), 2)

        # Minimum airtime across all machines, used for deadlines and duty cycle
        min_toa_int = min(packet_toa_ms(payload, mach.sf, config) for mach in machines)

        limit = config.network.duty_cycle_limit
        if limit is not None and min_toa_int > limit * period:
            legal = [p for p in eligible_periods if min_toa_int <= limit * p]
            if not legal:
                msg = (
                    f"Payload {payload} B ({min_toa_int} ms) breaks duty cycle {limit} "
                    f"for every period in {eligible_periods}."
                )
                raise ValueError(
                    msg,
                )
            period = min(legal)

        num_instances = horizon_ms // period

        cyclic_cfg = getattr(config, "cyclic_executive", None)
        deadline_mode = (
            getattr(cyclic_cfg, "deadline_mode", "slack") if cyclic_cfg else "slack"
        )

        for k in range(num_instances):
            release = k * period
            if deadline_mode == "period":
                raw_deadline = release + period
            else:
                raw_deadline = release + int(
                    config.traffic.deadline_slack_factor * min_toa_int,
                )
            # Clamp to hypercycle boundary AND ensure at least within period
            deadline = min(raw_deadline, release + period, horizon_ms)
            # Deadline must be > release
            if deadline <= release:
                deadline = min(release + min_toa_int, horizon_ms)

            packets.append(
                Packet(
                    id=pid,
                    release_time=release,
                    deadline=deadline,
                    priority=priority,
                    payload_size=payload,
                    device_id=dev,
                    period=period,
                ),
            )
            pid += 1

    return packets
