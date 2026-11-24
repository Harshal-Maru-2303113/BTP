"""Paired single-gateway deadline experiments. Run from the repository root on Linux."""
import argparse
import csv
import multiprocessing
import random
import signal
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from baselines import DEADLINE_CONSTRAINED_BASELINES, _run_deadline_baseline_scheduler
from config_loader import load_config
from data_structures import INF, Packet
from lorawan_energy import compute_energy_matrix
from lorawan_toa import compute_toa_matrix, packet_toa_ms
from packet_generator import create_machines
from scheduler.cyclic_hypercycle_wrapper import run_cyclic_hypercycle_scheduler
from validator.invariant_checker import check_schedule_validity

# period, frame, channels, receivers, release pattern, relative deadline, payloads
SCENARIOS = {
    "staggered": (20000, 500, 8, 8, "uniform", 2000, (10, 20, 30, 50)),
    "weak_links": (40000, 500, 3, 4, "uniform", 600, (10, 20, 30, 50)),
    "alarm_groups": (20000, 200, 3, 3, "groups", 150, (10, 20, 30, 50)),
    "large_payload": (40000, 500, 3, 2, "groups", 350, (30, 50, 80, 100)),
    "synchronized": (20000, 10000, 8, 8, "aligned", 20000, (10, 20, 30, 50)),
}
SEEDS = (17, 42, 73)
NAMES = ("First-fit", "EDF", "LTF", "STF", "SF-first")


def workload(scenario, seed, device_count=1000):
    period, frame, channels, receivers, pattern, deadline, sizes = SCENARIOS[scenario]
    cfg = load_config()
    horizon = 10 * period
    cfg.network.hypercycle_duration_ms = horizon
    cfg.network.hypercycle_duration_s = horizon / 1000
    cfg.network.num_channels = channels
    cfg.gateway.max_concurrent_demodulations = receivers
    cfg.cyclic_executive.minor_cycle_duration_ms = frame
    cfg.cyclic_executive.minor_cycle_duration_s = frame / 1000
    machines = create_machines(cfg)
    rng = random.Random(seed)
    packets, sf_limits = [], []
    for device in range(device_count):
        phase = rng.randrange(period) if pattern == "uniform" else 0
        if pattern == "groups":
            phase = rng.randrange(period // frame) * frame
        payload = rng.choice(sizes)
        priority = 10 if rng.random() < 0.2 else 1
        sf_limits.append(rng.choice((7, 7, 8, 9)) if scenario == "weak_links" else 7)
        for cycle in range(10):
            release = phase + cycle * period
            packets.append(Packet(len(packets), release, min(horizon, release + deadline),
                                  priority, payload, device, period))
    P = compute_toa_matrix(packets, machines, cfg)
    for p in packets:
        for j, machine in enumerate(machines):
            if machine.sf < sf_limits[p.device_id]:
                P[p.id][j] = INF
    E = compute_energy_matrix(packets, machines, cfg, P)
    return cfg, machines, packets, P, E


def channel_pairs(scenario, seed):
    """Sensitivity experiment with 500 pairs and ten releases per device."""
    fraction = int(scenario.rsplit("_", 1)[1]) / 100
    rng = random.Random(seed)
    cfg = load_config()
    period, frame = 50000, 100
    horizon = 10 * period
    cfg.network.num_channels = cfg.gateway.max_concurrent_demodulations = 2
    cfg.network.hypercycle_duration_s = horizon / 1000
    cfg.network.hypercycle_duration_ms = horizon
    cfg.cyclic_executive.minor_cycle_duration_s = frame / 1000
    cfg.cyclic_executive.minor_cycle_duration_ms = frame
    machines = create_machines(cfg)
    packets, masks = [], []
    for pair in range(500):
        payload = rng.choice((10, 20, 30))
        duration = packet_toa_ms(payload, 7, cfg)
        masked = rng.random() < fraction
        channel = rng.randrange(2)
        for member in range(2):
            priority = 10 if rng.random() < 0.2 else 1
            for cycle in range(10):
                r = cycle * period + pair * frame
                d = r + duration + (5 if member == 0 else 12)
                packets.append(Packet(len(packets), r, d, priority, payload, 2*pair+member, period))
                masks.append(channel if masked and member == 1 else None)
    P = compute_toa_matrix(packets, machines, cfg)
    for p, channel in zip(packets, masks):
        if channel is not None:
            for j, machine in enumerate(machines):
                if machine.channel != channel:
                    P[p.id][j] = INF
    E = compute_energy_matrix(packets, machines, cfg, P)
    return cfg, machines, packets, P, E


def expire(*_):
    raise TimeoutError("scheduler CPU budget exceeded")


def compare(task):
    scenario, seed, budget, frame_override, device_count = task
    pairs = scenario.startswith("channel_pairs_")
    instance = channel_pairs(scenario, seed) if pairs else workload(scenario, seed, device_count)
    cfg, machines, packets, P, E = instance
    if frame_override:
        cfg.cyclic_executive.minor_cycle_duration_ms = frame_override
        cfg.cyclic_executive.minor_cycle_duration_s = frame_override / 1000
    horizon = cfg.network.hypercycle_duration_ms
    receivers = cfg.gateway.max_concurrent_demodulations
    args = dict(packets=packets, machines=machines, P_full=P, E_full=E)
    runs = {"Cyclic": lambda: run_cyclic_hypercycle_scheduler(**args, config=cfg)}
    for name, fn in zip(NAMES, DEADLINE_CONSTRAINED_BASELINES.values()):
        runs[name] = lambda fn=fn: fn(**args, H_ms=horizon, max_demod=receivers)
    runs["Priority EDF"] = lambda: _run_deadline_baseline_scheduler(
        **args, H_ms=horizon, max_demod=receivers,
        packet_sort_key=lambda p: (p.deadline, -p.priority, p.release_time, p.id))
    if pairs:
        def scarcity_key(p):
            window = p.deadline - p.release_time
            options = sum(t <= window for t in P[p.id])
            return p.release_time, options, p.deadline, -p.priority, p.id
        runs["Scarcity-first"] = lambda: _run_deadline_baseline_scheduler(
            **args, H_ms=horizon, max_demod=receivers, packet_sort_key=scarcity_key)
    order = ["Cyclic"] if frame_override else list(runs)
    random.Random(seed).shuffle(order)
    rows = []
    signal.signal(signal.SIGPROF, expire)
    for name in order:
        row = dict(scenario=scenario, seed=seed, algorithm=name, frame_ms=cfg.cyclic_executive.minor_cycle_duration_ms, offered=len(packets),
                   critical_offered=sum(p.priority == 10 for p in packets),
                   eligible=sum(min(r) < INF for r in P))
        start = time.perf_counter()
        cpu = time.process_time()
        signal.setitimer(signal.ITIMER_PROF, budget)
        try:
            schedule = runs[name]()
            row["status"] = "ok"
        except TimeoutError:
            row["status"] = "timeout"
        finally:
            signal.setitimer(signal.ITIMER_PROF, 0)
        row.update(cpu_s=round(time.process_time()-cpu, 4),
                   wall_s=round(time.perf_counter()-start, 4))
        if row["status"] == "ok":
            entries = schedule.entries
            check_schedule_validity(entries, machines, horizon, receivers)
            scheduled = {e.packet_id for e in entries}
            dropped = set(schedule.dropped_packet_ids)
            assert not scheduled & dropped and scheduled | dropped == set(range(len(packets)))
            loads = [0] * len(machines)
            for e in entries:
                p = packets[e.packet_id]
                duration = P[p.id][e.machine_id]
                assert 0 < duration < INF and e.finish_time - e.start_time == duration
                assert p.release_time <= e.start_time and e.finish_time <= p.deadline
                loads[e.machine_id] += duration
            energy = sum(E[e.packet_id][e.machine_id] for e in entries)
            row.update(scheduled=len(entries), critical=sum(packets[i].priority == 10 for i in scheduled),
                       priority_sum=sum(packets[i].priority for i in scheduled),
                       energy_mj=round(energy, 3), mj_per_scheduled=round(energy/len(entries), 5) if entries else None,
                       max_machine_load_ms=max(loads),
                       last_finish_ms=max((e.finish_time for e in entries), default=0))
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--budget", type=float, default=45)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--suite", choices=("traffic", "pairs", "frames", "extended", "scaling"), default="traffic")
    opts = parser.parse_args()
    scenarios = SCENARIOS if opts.suite == "traffic" else [f"channel_pairs_{x}" for x in (0, 50, 100)]
    frames = (200, 500) if opts.suite == "frames" else (None,)
    if opts.suite == "extended":
        scenarios = ("staggered",)
        frames = (SCENARIOS["staggered"][1],)
    devices = (1000,)
    if opts.suite == "scaling":
        scenarios = ("alarm_groups", "large_payload")
        devices = (100, 500, 1000, 2000, 5000)
    tasks = [(s, seed, opts.budget, frame, count) for count in devices
             for seed in SEEDS for s in scenarios for frame in frames]
    cols = ["scenario", "seed", "algorithm", "offered", "critical_offered", "eligible", "status", "cpu_s", "wall_s", "scheduled", "critical", "priority_sum", "energy_mj", "mj_per_scheduled", "max_machine_load_ms"]
    if opts.suite == "scaling":
        cols.append("last_finish_ms")
    if opts.suite in ("frames", "extended"):
        cols.append("frame_ms")
    names = {"traffic": "stress", "pairs": "channel_pairs", "frames": "frame_sweep", "extended": "extended", "scaling": "scaling"}
    output = opts.output or Path(f"output/deadline_{names[opts.suite]}_10k.csv")
    if opts.suite == "scaling" and opts.output is None:
        output = Path("output/deadline_packet_scaling.csv")
    with output.open("w", newline="") as file, ProcessPoolExecutor(opts.workers, mp_context=multiprocessing.get_context("fork")) as pool:
        writer = csv.DictWriter(file, cols, extrasaction="ignore")
        writer.writeheader()
        for rows in pool.map(compare, tasks):
            writer.writerows(rows)
            file.flush()
            print(rows[0]["scenario"], rows[0]["seed"], "finished", flush=True)


if __name__ == "__main__":
    main()
