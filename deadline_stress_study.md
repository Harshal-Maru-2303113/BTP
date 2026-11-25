# What extra scheduling time buys at 10,000 packets

On grouped alarms, the cyclic scheduler admitted a median 96.02% of critical packets before their deadline, compared with 47.62% for EDF. EDF admitted 50 more packets overall and finished planning in 1.10 CPU seconds, compared with 6.71 seconds for cyclic. These medians cover three device populations with 10,000 packets each. Next-Fit finished in 0.68 CPU seconds and admitted 4,200 packets on time, including 41.43% of critical packets. The complete tables compare cyclic with First-Fit, Next-Fit, EDF and SF-Greedy on each workload.

## Where the baselines won

- **Staggered periodic reporting.** EDF scheduled a median 9,997 packets in 4.03 CPU seconds. Cyclic planning reached the 45-second limit on all seeds. An extended run completed in a median 66.73 seconds with 9,707 on-time packets. It also used more modeled energy per scheduled packet.
- **Weak-link SF restrictions.** EDF admitted 9,825 packets versus 8,836 for cyclic. Cyclic used 34.44 modeled mJ per scheduled packet versus 36.37 for EDF. Different admitted sets affect that comparison.
- **Large payload bursts.** Cyclic admitted 91.79% of critical packets, compared with 38.46% for EDF. EDF admitted 3,700 packets in 1.05 CPU seconds, compared with 3,660 in 6.73 seconds for cyclic.
- **Synchronized reporting with period-length deadlines.** All four baselines scheduled every packet on all three traces. Next-Fit finished in a median 0.43 CPU seconds and First-Fit in 1.93 seconds. Cyclic reached the 45-second limit on every trace. Its eventual schedule quality is unknown here.

## Channel eligibility and frame size

Every 100 ms a pair of packets arrives, with deadlines 5 and 12 ms beyond its SF7 airtime. Devices use 10, 20 or 30-byte payloads. The second device may be restricted to either channel, chosen uniformly. The same traces were dispatched with three cyclic frame lengths. When every second device was restricted, EDF and 100 ms cyclic frames admitted a median 7,610 packets. Next-Fit admitted 7,440. Cyclic frames of 200 ms admitted 9,400, while 500 ms frames admitted 5,640. These results describe a frame sweep on the same three seeds. The controlled channel eligibility table reports all four baselines at each restriction level.

![Critical admission against planning time and channel eligibility against frame size](output/deadline_stress_10k.png)

## Workload and measurement protocol

The main suite used 1,000 devices sending ten uplinks each. For each of seeds 17, 42 and 73, device payload, phase and class were chosen once and repeated over ten periods. Each device had a 20% probability of critical priority 10, with ordinary priority 1 otherwise. Thus the ten cycles are correlated and there are three independent seed populations per scenario. Frames and deadlines below are in milliseconds. U = uniform per-device offset; G = devices assigned uniformly to release groups at frame boundaries; S = simultaneous release at the start of each period.

| Scenario | Period (s) | Cyclic frame | Channels / receivers | Arrival | Relative deadline | Payloads (bytes) |
|---|---:|---:|---:|:---:|---:|---|
| Staggered | 20 | 500 | 8 / 8 | U | 2,000 | 10, 20, 30, 50 |
| Weak links | 40 | 500 | 3 / 4 | U | 600 | 10, 20, 30, 50 |
| Grouped alarms | 20 | 200 | 3 / 3 | G | 150 | 10, 20, 30, 50 |
| Large payloads | 40 | 500 | 3 / 2 | G | 350 | 30, 50, 80, 100 |
| Synchronized | 20 | 10,000 | 8 / 8 | S | 20,000 | 10, 20, 30, 50 |

The simulator uses its real airtime formula, SF7–SF12, configured 1% airtime-to-period eligibility filter, and Class A cycle energy model. In the weak-link case the device minimum SF is sampled from (7, 7, 8, 9). Deadlines are clipped to the simulated horizon. Grouped alarms model repeated deadline-constrained bursts; they are synthetic, without a field-measured arrival distribution. The channel-pair experiment used a 50 s period, 500 pairs, two channels and two receivers.

Every method receives identical packet identities, airtimes, energy and receiver limits for a given trace. The cyclic scheduler additionally imposes frame boundaries, while the baselines may use the whole horizon. Comparisons concern the end-to-end policies and include this architectural difference. All completed schedules passed independent interval, release, deadline, machine, airtime, receiver occupancy and scheduled/dropped partition checks. Admission counts represent planned transmissions. Radio losses, gateway hardware runtime and battery lifetime were not measured. Peak machine load in the CSV is accumulated over the full horizon for every scheduler; compare admitted work before interpreting a smaller load as better.

The traffic and paired-channel suites evaluated cyclic, First-Fit, Next-Fit, EDF and SF-Greedy. All five methods were rerun on the same workload seeds. Process CPU and elapsed times enclose one scheduler call including its own bookkeeping and exclude scenario construction, common input matrices and independent validation. Concurrent workers executed independent trials. Timing depends on host load and CPU frequency. A common 45 CPU-second ceiling was imposed per method on each trace. Timed-out runs carry no quality score. The staggered retries used 180 CPU seconds. These full-horizon timings do not establish the time needed to plan each individual frame on a gateway.

## Packet-count sweep

[Graphs for 1,000 through 50,000 offered packets](output/packet_scaling/README.md) compare machine load, last finish, energy, planning time and admissions as the number of devices increases.

## Reproduction and evidence

From the repository root run the following on Linux. The traffic, pairs, frames and extended sweeps used 5, 3, 4 and 3 workers respectively.

```bash
python benchmark_deadline_stress.py --suite traffic --workers 5
python benchmark_deadline_stress.py --suite pairs --workers 3
python benchmark_deadline_stress.py --suite frames --workers 4
python benchmark_deadline_stress.py --suite extended --budget 180 --workers 3
MPLBACKEND=Agg python summarize_deadline_stress.py
```

[All comparison tables](output/deadline_stress_tables.md) · [Traffic trials](output/deadline_stress_10k.csv) · [Channel-pair controls](output/deadline_channel_pairs_10k.csv) · [Matched frame sweep](output/deadline_frame_sweep_10k.csv) · [Extended runs](output/deadline_extended_10k.csv)
