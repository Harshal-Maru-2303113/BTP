# Scaling the LoRaWAN schedulers to 50,000 packets

Run `python plot_packet_scaling.py` from the repository root to bundle the seven graphs into a PDF. Each point is the median over the same three device-population seeds (17, 42, 73). The tables beneath the plots give the endpoint values for all five schedulers.

| Measure | Figure | Interpretation |
|---|---|---|
| Machine-load makespan | [Busiest machine airtime](machine_makespan.png) | Maximum total scheduled airtime on any logical channel/SF machine over the full horizon, in seconds. Algorithms may admit different packets. |
| Timeline makespan | [Last on-time finish](calendar_makespan.png) | Maximum finish time among admitted packets, measured from simulation time zero. Periodic releases keep this value close to the scenario horizon. The panels use separate zoomed vertical axes. |
| Total modeled energy | [Device-cycle energy](total_energy.png) | Sum of Class A cycle energy for scheduled packets, in joules. Omits dropped packets, retransmissions and gateway computation. |
| Energy per admitted packet | [Energy per packet](energy_per_packet.png) | Total modeled energy divided by the number scheduled in that run, in millijoules. Payload and SF mix can differ among admitted sets. |
| Scheduling runtime | [CPU time](planning_time.png) | Process CPU seconds per whole schedule on the benchmark host, using a logarithmic time axis. The CSV also records elapsed wall time. |
| Service volume | [All packets on time](on_time_packets.png) | Number of packets scheduled within release and deadline limits. Use this graph alongside machine load and energy. |
| Critical service | [Critical admission rate](critical_admission.png) | Percentage of offered priority-10 packets scheduled on time. |

## Experiment

For each of 1,000, 5,000, 10,000, 20,000 and 50,000 offered packets, each device sends ten periodic uplinks. Increasing the horizontal coordinate adds devices. For a given scenario and seed, the smaller populations are prefixes of the larger populations. All schedulers receive the same generated packet set, eligibility, airtime and energy matrices. First-Fit, Next-Fit, EDF and SF-Greedy may plan across the full horizon. The cyclic scheduler uses minor frames and its existing carryover policy.

| Scenario | Devices | Simulated horizon | Channel count / receiver paths | Frame | Relative deadline | Payload choices |
|---|---:|---:|---:|---:|---:|---|
| Grouped alarms | 100–5,000 | 200 s | 3 / 3 | 200 ms | 150 ms | 10, 20, 30, 50 bytes |
| Large payload bursts | 100–5,000 | 400 s | 3 / 2 | 500 ms | 350 ms | 30, 50, 80, 100 bytes |

Each device draws a phase on a frame boundary and a fixed payload. The chance of critical priority is 20%. The benchmark uses the repository's real airtime formula, 1% airtime-to-period eligibility filter and modeled device-cycle energy. Time encloses the scheduler call and excludes workload generation and independent validation. Four worker processes ran independent trials. Each workload was rerun for the cyclic scheduler and the four comparison policies. Timing depends on implementation and host load. A 180 CPU-second budget applied equally to each scheduler invocation.

To reproduce from the project root on Linux:

```bash
python benchmark_deadline_stress.py --suite scaling --workers 4 --budget 180
python plot_packet_scaling.py
```

[Per-run measurements](../deadline_packet_scaling.csv) · [Benchmark runner](../../benchmark_deadline_stress.py) · [Plot generator](../../plot_packet_scaling.py)
