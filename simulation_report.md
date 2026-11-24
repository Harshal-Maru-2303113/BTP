# Large-Scale LoRaWAN Scheduling Simulation Report
## Empirical Evaluation Across Problem Sizes n = 100 to 6,000

---

### 1. Summary

> [!WARNING]
> **Partial run.** This run stopped at n = 6,000 because the machine ran low on memory, so sizes up to n = 10,000 are not covered here. To finish it, run `python simulate_scaling.py --runs 10 --workers 6`, which writes `output/large_scale_simulation.json` and resumes compatible entries matching the base seed, trial count and machine count, then `python plot_scaling_results.py`, then update this report.

`simulate_scaling.py` ran **12 problem sizes** from **n = 100 to n = 6,000 packets**, with **10 seeded trials per size** (120 instances, 600 algorithm runs).

The model:
- **m = 48 machines**: 8 channels × 6 Spreading Factors (SF7 to SF12).
- **Traffic**: application payloads of 20, 50, 100 or 200 bytes, plus the 13-byte LoRaWAN header, with the Semtech SX1276 Time-on-Air formula.
- **Link constraints**: each packet has a minimum SF from 7 to 10, standing in for distance.

This is a load-balancing stress model. It has no release times, deadlines, demodulation limit or duty cycle, and 200-byte payloads at SF12 are illegal in EU868. So it does not represent EU868-compliant operation.

---

### 2. Results (Averages per n)

Ratios divide makespan by a **proven lower bound on OPT**, the larger of w\* and the bound from `theoretical_lower_bound`. They are upper bounds on the true ratio to OPT. OPT itself is not known at these sizes.

| Packets (n) | 2-Approx (ms) | Greedy (ms) | Min-Min (ms) | Max-Min (ms) | Random (ms) | 2-Approx / LB | Max-Min / LB | 2-Approx / LB, worst trial |
|---|---|---|---|---|---|---|---|---|
| **100** | 3,843 | 2,606 | 2,746 | 2,010 | 21,487 | 1.990 | 1.040 | 2.000 |
| **250** | 4,784 | 4,465 | 4,552 | 3,280 | 46,732 | 1.790 | 1.230 | 2.000 |
| **500** | 9,938 | 8,006 | 7,420 | 6,184 | 72,968 | 1.850 | 1.150 | 2.000 |
| **750** | 14,232 | 10,911 | 10,569 | 8,943 | 122,871 | 1.770 | 1.110 | 2.000 |
| **1,000** | 18,410 | 13,512 | 13,329 | 11,691 | 143,494 | 1.730 | 1.100 | 1.880 |
| **1,500** | 27,646 | 19,400 | 18,259 | 17,041 | 207,224 | 1.740 | 1.070 | 1.870 |
| **2,000** | 37,261 | 25,480 | 24,828 | 23,081 | 272,927 | 1.730 | 1.070 | 1.860 |
| **2,500** | 44,772 | 30,282 | 29,605 | 27,814 | 326,635 | 1.700 | 1.060 | 1.790 |
| **3,000** | 54,102 | 36,238 | 35,070 | 33,666 | 387,937 | 1.690 | 1.050 | 1.790 |
| **4,000** | 73,366 | 47,479 | 46,783 | 45,219 | 514,143 | 1.720 | 1.060 | 1.860 |
| **5,000** | 92,098 | 58,985 | 58,084 | 56,157 | 628,333 | 1.720 | 1.050 | 1.810 |
| **6,000** | 110,707 | 70,039 | 69,261 | 67,486 | 750,108 | 1.730 | 1.050 | 1.800 |

---

### 3. Figures

#### Figure 1: Dashboard (2×2 Overview)
Generated figure: `output/simulation_dashboard.png`.

#### Figure 2: Makespan Scaling Across All 5 Algorithms
Generated figure: `output/makespan_scaling.png`.

#### Figure 3: Makespan of the Coordinated Schedulers
Generated figure: `output/makespan_zoom_scaling.png`.

#### Figure 4: Ratio to the Lower Bound
Generated figure: `output/ratio_scaling.png`.

#### Figure 5: Runtime (Log-Log Scale)
Generated figure: `output/runtime_scaling.png`.

---

### 4. Findings

1. **Max-Min has the lowest makespan at every size.** At n = 6,000, Max-Min averages 67,486 ms against 110,707 ms for the 2-approximation, which is 64% higher. Greedy and Min-Min are close to Max-Min.
2. **The 2-approximation stays within its bound in every trial.** The worst trial's ratio to LB is at most 2.000 in the table, which matches load ≤ 2w\*.
3. **Random assignment is far worse than all coordinated algorithms**, at 750,108 ms for n = 6,000. It measures load only and does not model ALOHA collisions.

### 5. Runtime

Mean seconds per instance:

| n | 2-Approx | Greedy | Min-Min | Max-Min |
|---|---|---|---|---|
| 100 | 0.12 | 0.000 | 0.02 | 0.02 |
| 1,000 | 6.37 | 0.020 | 2.88 | 2.30 |
| 6,000 | 124.26 | 0.110 | 97.54 | 73.12 |

Runs shared 3 to 6 worker processes, so these are comparative, not precise.
