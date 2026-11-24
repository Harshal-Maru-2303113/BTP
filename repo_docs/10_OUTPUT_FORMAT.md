# Output Format Reference

## Generated Files

### output/schedule.json

```json
{
  "feasible": true,
  "makespan_ms": 90150,              // Timeline span (latest finish time)
  "machine_makespan_ms": 2105,       // Max machine load
  "approx_w_star": 1053,             // Binary search threshold
  "num_scheduled": 224,
  "num_dropped": 0,
  "energy_stats": {                  // Phase 1.5 energy metrics
    "initial_energy_mj": 5945.077,
    "optimized_energy_mj": 5922.664,
    "energy_saved_mj": 22.413,
    "energy_reduction_pct": 0.38,
    "downshift_moves": 3,            // SF changes that save energy
    "rebalance_moves": 120,          // Same-SF load moves, no energy saved
    "scheduled_energy_mj": 5922.664
  },
  "schedule": [
    {
      "packet_id": 35,
      "machine_id": 0,
      "sf": 7,
      "channel": 0,
      "release_time_ms": 0,
      "start_time_ms": 0,
      "finish_time_ms": 62,
      "deadline_ms": 20000,
      "deadline_met": true
    }
  ],
  "dropped_packet_ids": []
}
```

### output/stats.json

Sections:
1. **`summary`**: total/scheduled/dropped counts, makespans, utilisation
2. **`ilp_comparison`** (with `--ilp`): ILP makespan, `ilp_proven_optimal`, compared packets, ratio, `ratio_at_most_2`
3. **`per_sf`**: packets/airtime/avg_toa per SF (7–12)
4. **`per_channel`**: packets/airtime/utilisation per channel (0–7)
5. **`per_machine`**: load per (SF, CH) pair (48 entries)
6. **`demod_profile`**: max concurrent, limit, within_limit
7. **`dropped_packets_detail`**: per-packet drop forensics
8. **`energy`**: Phase 1.5 initial/optimized energy, savings, scheduled radio energy
9. **`cyclic_executive`, `per_cycle_summary`, `recovered_packet_ids`**: cyclic mode only
10. **`timing`**: toa_computation_s, scheduling_s

### output/baseline_comparison.json
Algorithm comparison results with makespans, times, the proven lower bound and, with `--ilp`, the ILP value and whether it is proven.

### output/stress_test_results.json
5 suites of benchmark results, with `lower_bound` and `ratio_to_lb` for each algorithm.

### output/large_scale_simulation.json
Aggregated statistics per problem size with 10 trials each. The current file is a partial run up to n=6,000.

### output/*.png
Publication-quality plots:
- `makespan_scaling.png` — all 5 algorithms
- `makespan_zoom_scaling.png` — coordinated schedulers only
- `ratio_scaling.png` — makespan over a proven lower bound on OPT
- `runtime_scaling.png` — log-log execution time
- `simulation_dashboard.png` — 2×2 composite
- `adversarial_min_min_failure.png` — Suite 3 bar chart
- `adversarial_unrelated_failure.png` — Suite 5 bar chart

---

## Console Output (main.py)

Structured sections:
```
[Config]      — channels, SFs, machines, hypercycle, max demod
[Traffic]     — end devices, total packets, machines
[ToA Matrix]  — min/max/mean ToA, computation time
[Scheduling]  — completion time, feasible, scheduled/dropped, makespan, w*
[ILP Solver]  — (if --ilp) best makespan, proven or not, ratio
[Validation]  — non-preemption, release, deadlines, single scheduling, demod limit
[Output]      — file paths
SUMMARY       — final counts, timeline span, machine makespan, ratio
```

---

## Key Metrics to Understand

| Metric | What It Means |
|---|---|
| `makespan_ms` | Latest chronological finish time across the timeline (default run: 90,150 ms of 100,000 ms) |
| `machine_makespan_ms` | Maximum total airtime on any single machine (default run: 2,145 ms) |
| `approx_w_star` | Lower bound: OPT ≥ w* for the last Phase 1 packets (default run: 1,075 ms) |
| `machine_makespan / ILP` | Ratio to the best solution found (default run: 2,145 / 1,240 = 1.730; 1,240 is not proven optimal) |
| `max_concurrent` | Peak simultaneous receptions (must be ≤ limit; default run reaches 8/8) |
| `drop_rate_pct` | Percentage of packets dropped (default run: 0%; slack mode: 64.29%) |
