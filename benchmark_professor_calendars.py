"""Construct and independently check first-attempt calendars for the published frame workloads."""

import argparse
import csv
import hashlib
import heapq
from contextlib import ExitStack
from itertools import product
from math import lcm
from pathlib import Path
from typing import NamedTuple

from benchmark_professor_nodes import NODES, SEEDS
from professor_baseline import SLOT_SECONDS, Stream, generate_streams, multicast_ack_seconds


class Placement(NamedTuple):
    """One first attempt in absolute seconds, with one receiver per channel."""

    node: int
    release_s: int
    channel: int
    sf: int
    start_s: int
    end_s: int


def construct(streams: list[Stream], horizon: int, ack: int) -> list[Placement]:
    """Prefer ready jobs with earlier deadlines, then longer slots and smaller stream IDs."""
    arrivals = sorted((r, i) for i, s in enumerate(streams) for r in range(0, horizon, s.period_s))
    cursor = 0
    pending = []
    entries = []
    for frame in range(0, horizon, 100):
        start, end = frame + 2, frame + 100 - ack - 5
        free = [start] * 8
        for t in range(start, end):
            while cursor < len(arrivals) and arrivals[cursor][0] <= t:
                release, node = arrivals[cursor]
                stream = streams[node]
                heapq.heappush(pending, (release + stream.period_s, -SLOT_SECONDS[stream.minimum_sf], node, release))
                cursor += 1
            deferred = []
            for channel, available in enumerate(free):
                if available > t:
                    continue
                while pending:
                    job = heapq.heappop(pending)
                    deadline, neg_duration, node, release = job
                    finish = t - neg_duration
                    if finish > deadline:
                        continue
                    if finish > end:
                        deferred.append(job)
                        continue
                    free[channel] = finish
                    entries.append(Placement(node, release, channel, streams[node].minimum_sf, t, finish))
                    break
            for job in deferred:
                heapq.heappush(pending, job)
    return entries


def verify(streams: list[Stream], horizon: int, ack: int, entries: list[Placement]) -> tuple[int, int, int]:
    """Check source-linked releases, eligibility, frame bounds and exclusive receiver/channel time."""
    deadlines = {(i, r): r + s.period_s for i, s in enumerate(streams) for r in range(0, horizon, s.period_s)}
    released = len(deadlines)
    busy = set()
    for node, release, channel, sf, start, finish in entries:
        deadline = deadlines.pop((node, release), None)
        frame = start // 100 * 100
        if deadline is None or not release <= start < finish <= deadline or finish > horizon:
            raise ValueError("Duplicate, unknown or out-of-window release in calendar")
        stream = streams[node]
        duration = finish - start
        if (
            sf not in SLOT_SECONDS
            or sf < stream.minimum_sf
            or duration != SLOT_SECONDS[sf]
            or 100 * duration > stream.period_s
        ):
            raise ValueError("Ineligible airtime or spreading factor in calendar")
        if channel not in range(8) or start < frame + 2 or finish > frame + 100 - ack - 5:
            raise ValueError("Transmission outside reserved first-attempt resources")
        for second in range(start, finish):
            if (channel, second) in busy:
                raise ValueError("Overlapping transmissions on a receiver/channel")
            busy.add((channel, second))
    expired = sum(deadline <= horizon for deadline in deadlines.values())
    return released, expired, len(deadlines) - expired


def main() -> None:
    """Rebuild all 60 witnesses and optionally export every validated placement."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("output"))
    parser.add_argument("--summary", type=Path, default=Path("output/professor_first_attempt_calendars.csv"))
    parser.add_argument("--placements", type=Path, help="Optional CSV of individual transmissions")
    args = parser.parse_args()
    studies = (
        ("full_grid", "professor_hyperperiod.csv", (100, 250, 500, 750, 1000)),
        ("unrestricted", "professor_unrestricted_cases.csv", (*NODES, 750, 1000)),
    )
    summary = []
    with ExitStack() as stack:
        writer = None
        case_fields = ("profile", "nodes", "seed")
        if args.placements:
            writer = csv.writer(stack.enter_context(args.placements.open("w", newline="")))
            writer.writerow((*case_fields, *Placement._fields))
        for profile, filename, populations in studies:
            with (args.results_dir / filename).open(newline="") as source:
                rows = [r for r in csv.DictReader(source) if r.get("profile", profile) == profile]
            cases = [(int(row["nodes"]), int(row["seed"])) for row in rows]
            if len(cases) != len(set(cases)) or set(cases) != set(product(populations, SEEDS)):
                msg = f"Unexpected or missing {profile} cases"
                raise ValueError(msg)
            for (nodes, seed), row in sorted(zip(cases, rows, strict=True)):
                grid = profile == "full_grid"
                streams = generate_streams(nodes, seed, 0, full_period_grid=grid)
                hyperperiod = lcm(*(s.period_s for s in streams))
                horizon = hyperperiod if grid else int(row["observed_s"])
                if int(row["hyperperiod_s"]) != hyperperiod or (not grid and horizon != 10000):
                    raise ValueError("Published horizon disagrees with reconstructed workload")
                ack = multicast_ack_seconds(nodes)
                entries = construct(streams, horizon, ack)
                released, expired, pending = verify(streams, horizon, ack, entries)
                if released != int(row["released"]) or expired or (grid and pending):
                    msg = f"Failed to establish first-attempt feasibility for {profile}, {nodes}, {seed}"
                    raise ValueError(msg)
                digest = hashlib.sha256()
                for entry in entries:
                    digest.update((",".join(map(str, entry)) + "\n").encode("ascii"))
                    if writer:
                        writer.writerow((profile, nodes, seed, *entry))
                summary.append(
                    dict(
                        profile=profile,
                        nodes=nodes,
                        seed=seed,
                        horizon_s=horizon,
                        released=released,
                        published_expired=int(row["expired"]),
                        scheduled=len(entries),
                        expired=expired,
                        pending=pending,
                        placements_sha256=digest.hexdigest(),
                    ),
                )
    with args.summary.open("w", newline="") as target:
        output = csv.DictWriter(target, fieldnames=summary[0])
        output.writeheader()
        output.writerows(summary)


if __name__ == "__main__":
    main()
