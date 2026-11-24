# What extra scheduling time buys at 10,000 packets

**Grouped alarm traffic was the clearest use case.** In this experiment, cyclic packing achieved the highest total priority served among all seven schedulers on every seed. Against ordinary earliest-deadline-first (EDF), it scheduled a median 96.02% of critical packets by deadline versus 47.62%. A priority-aware EDF control raised that figure to 94.76%, showing that much of the gain comes from respecting priority at admission. The remaining advantage has a measurable price.

| Grouped alarms | Cyclic | Priority-aware EDF | Ordinary EDF |
|---|---:|---:|---:|
| Packets scheduled by deadline, of 10,000 | 4,800 | 4,860 | 4,850 |
| Critical packets on time, % of critical offered | 96.02% | 94.76% | 47.62% |
| CPU seconds per whole schedule | 5.50 | 0.96 | 0.99 |
| Modeled mJ per scheduled packet | 26.14 | 25.88 | 25.99 |

Each column reports medians across three device populations. The matched-seed comparison below gives the decision an operator would actually make. Let an ordinary on-time packet have value 1 and a critical packet have value V. If N packets finish on time and C of them are critical, service value is N + (V−1)C. The break-even column compares service only. Gateway compute cost is separate.

| Alarm seed | Additional critical packets, cyclic minus priority EDF | Change in total on-time packets | Critical value for cyclic to win | Service gain at V=10 |
|---|---:|---:|---:|---:|
| 17 | +30 | −80 | V > 11/3 | +190 |
| 42 | +10 | −50 | V > 6 | +40 |
| 73 | +40 | −60 | V > 2.5 | +300 |

At V=10 the extra packing work bought 10–40 critical admissions per 10,000 requests, competing against a baseline that already understands priority. An operator seeking the most on-time packets would have preferred priority EDF on all three traces. The project’s factor-of-two proof covers machine-load assignment. It provides no critical-admission or delivery-ratio bound.

## Where the baselines won

- **Staggered periodic reporting.** EDF scheduled a median 9,997 packets in 2.25 CPU seconds. Cyclic planning reached the 45-second limit on all seeds. An extended run completed in a median 65.49 seconds with 9,707 on-time packets. It also used more modeled energy per scheduled packet.
- **Weak-link SF restrictions.** EDF admitted 9,825 packets versus 8,836 for cyclic. Cyclic used 34.44 modeled mJ per scheduled packet versus 36.37 for EDF. Different admitted sets affect that comparison.
- **Large payload bursts.** Priority EDF and cyclic both achieved a median critical admission rate of 91.79%. Priority EDF scheduled 3,720 packets in 0.98 CPU seconds, versus 3,660 in 5.83 seconds for cyclic. Shortest-time-first admitted 4,220 packets and achieved 41.33% critical admission.
- **Synchronized reporting with period-length deadlines.** First-fit scheduled every packet on all three traces, in a median 1.32 CPU seconds. Cyclic reached the 45-second limit on every trace. Its eventual schedule quality is unknown here.

## Channel eligibility and frame size

Consider two 10-byte packets released together with deadlines of 70 and 80 ms. At SF7 both need 62 ms. The earlier packet can use either of two channels, while the later one needs channel 0. All five stock baselines assign the earlier packet to channel 0 and admit one packet. With a 200 ms frame, cyclic packing assigns the flexible packet to channel 1 and admits both.

We built a separate sensitivity experiment around this example. Every 100 ms a pair arrives, with deadlines 5 and 12 ms beyond its SF7 airtime. Devices use 10, 20 or 30-byte payloads. The second device may be restricted to either channel, chosen uniformly. Exactly the same traces were dispatched with three frame lengths. When every second device was restricted, EDF and 100 ms cyclic frames admitted a median 7,610 packets. Cyclic frames of 200 ms admitted 9,400, while 500 ms frames admitted 5,640. A greedy baseline that processes the simultaneous packet with the fewest deadline-compatible options first admitted **all 10,000 on every trace**, achieving the count optimum on this constructed workload. The frame sweep was exploratory and used the same seeds to diagnose the mechanism; tuning on these seeds gives no independent estimate for a future workload.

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

The primary sweep used the existing five deadline-aware baselines and a priority-aware EDF control. The paired-channel suite also used scarcity-first ordering. Process CPU and elapsed times enclose one scheduler call including its own bookkeeping and exclude scenario construction, common input matrices and independent validation. Concurrent workers executed independent trials on an AMD Ryzen 7 7840HS with Python 3.14.10. Timing depends on host load and CPU frequency. A common 45 CPU-second ceiling was imposed per method on each trace. Timed-out runs carry no quality score. The staggered retries used 180 CPU seconds. These full-horizon timings do not establish the time needed to plan each individual frame on a gateway.

## Packet-count sweep

[Graphs for 1,000 through 50,000 offered packets](output/packet_scaling/README.md) compare machine load, last finish, energy, planning time and admissions as the number of devices increases.

## Reproduction and evidence

From the repository root run the following on Linux. The original traffic, pairs, frames and extended sweeps used 5, 3, 4 and 3 workers respectively.

```bash
python benchmark_deadline_stress.py --suite traffic --workers 5
python benchmark_deadline_stress.py --suite pairs --workers 3
python benchmark_deadline_stress.py --suite frames --workers 4
python benchmark_deadline_stress.py --suite extended --budget 180 --workers 3
MPLBACKEND=Agg python summarize_deadline_stress.py
```

[All comparison tables](output/deadline_stress_tables.md) · [Traffic trials](output/deadline_stress_10k.csv) · [Channel-pair controls](output/deadline_channel_pairs_10k.csv) · [Matched frame sweep](output/deadline_frame_sweep_10k.csv) · [Extended runs](output/deadline_extended_10k.csv)
