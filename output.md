# Output Specification & Verification Guide

This document describes all output formats, schemas, diagnostic metrics, and validation logs produced by the **LoRaWAN Hypercycle Scheduler**.

---

## Table of Contents
1. [Overview of Output Deliverables](#1-overview-of-output-deliverables)
2. [Schedule File (`output/schedule.json`)](#2-schedule-file-outputschedulejson)
3. [Statistics File (`output/stats.json`)](#3-statistics-file-outputstatsjson)
4. [Terminal Console Output](#4-terminal-console-output)
5. [Schedule Validity and System Invariants](#5-schedule-validity-and-system-invariants)
6. [Metric Interpretation: Machine Load vs. Timeline Span](#6-metric-interpretation-machine-load-vs-timeline-span)

---

## 1. Overview of Output Deliverables

The scheduler generates three primary forms of output:

1. **`output/schedule.json`**:
   The exact, deterministic transmission plan for every successfully scheduled packet, including assigned logical machine, channel, spreading factor, transmission start time, and finish time in milliseconds.
2. **`output/stats.json`**:
   Comprehensive quantitative analysis covering drop rates, makespan, optional ILP comparison, per-SF and per-channel utilization, concurrent demodulation profiles, and dropped packet forensics.
3. **Standard Console Output (`stdout`)**:
   Human-readable execution log displaying configuration, phase timings, invariant checks, and performance summaries.

---

## 2. Schedule File (`output/schedule.json`)

The schedule file contains the exact placement of all scheduled packets and the list of dropped packet IDs.

### Top-Level Schema

| Field | Type | Description |
| :--- | :--- | :--- |
| `feasible` | `bool` | `true` if every offered packet was admitted. |
| `makespan_ms` | `int` | **Timeline Calendar Span** (C_max_time): The latest completion time of any transmission along the hypercycle timeline (0 ≤ C_max_time ≤ H). |
| `machine_makespan_ms` | `int` | **Machine Load Makespan** (C_max_mach): The maximum cumulative transmission duration assigned to any single channel resource. |
| `approx_w_star` | `int` | The critical candidate makespan parameter w* converged upon by the Phase 1 binary search. |
| `num_scheduled` | `int` | Total count of packets successfully assigned and scheduled. |
| `num_dropped` | `int` | Total count of packets dropped. |
| `energy_stats` | `Object` | Phase 1.5 energy metrics, including `downshift_moves` and `rebalance_moves`. |
| `schedule` | `List[Object]` | Array of individual packet transmission assignments (ordered by machine and start time). |
| `dropped_packet_ids`| `List[int]` | Unique packet IDs that were not scheduled, in drop order. |

### Schedule Entry Schema

Each object within the `schedule` array represents one transmission slot:

| Field | Type | Unit | Description |
| :--- | :--- | :--- | :--- |
| `packet_id` | `int` | — | Unique packet instance identifier (0 ≤ id < n). |
| `machine_id` | `int` | — | Logical resource identifier (0 ≤ mid < m). |
| `sf` | `int` | — | Spreading factor utilized (SF in [7, 12]). |
| `channel` | `int` | — | Carrier frequency channel index (0 ≤ ch < N_ch). |
| `release_time_ms`| `int` | ms | Packet release instant (r_i). |
| `start_time_ms`| `int` | ms | Scheduled transmission start instant (s_i ≥ r_i). |
| `finish_time_ms`| `int` | ms | Scheduled transmission completion instant (f_i = s_i + p_ij). |
| `deadline_ms` | `int` | ms | Absolute deadline boundary (D_i). |
| `deadline_met` | `bool` | — | Verification invariant (f_i ≤ D_i). Always `true` for scheduled entries. |

### Concrete JSON Example

Shortened from a default run:

```json
{
  "feasible": true,
  "makespan_ms": 90150,
  "machine_makespan_ms": 2105,
  "approx_w_star": 1053,
  "num_scheduled": 224,
  "num_dropped": 0,
  "energy_stats": {
    "initial_energy_mj": 5945.077,
    "optimized_energy_mj": 5922.664,
    "energy_saved_mj": 22.413,
    "energy_reduction_pct": 0.38,
    "downshift_moves": 3,
    "rebalance_moves": 120,
    "scheduled_energy_mj": 5922.664
  },
  "schedule": [ "..." ],
  "dropped_packet_ids": []
}
```

---

## 3. Statistics File (`output/stats.json`)

The statistics file provides a complete quantitative breakdown across multiple system dimensions.

### Section Breakdown

#### 1. `summary`
High-level KPIs for the simulation:
* `total_packets`: Total packet instances generated across the hypercycle.
* `scheduled_packets`: Successfully scheduled packet count.
* `dropped_packets`: Dropped packet count.
* `drop_rate_pct`: Percentage of dropped packets ((dropped / total) × 100%).
* `makespan_ms`: Latest chronological completion time along the timeline (C_max_time).
* `machine_makespan_ms`: Maximum accumulated load on any single machine (C_max_mach).
* `hypercycle_ms`: Configured hypercycle horizon (H).
* `makespan_utilisation_pct`: Hypercycle timeline usage ((C_max_time / H) × 100%).
* `approx_w_star`: Candidate makespan w* identified by binary search.
* `feasible`: Overall schedule feasibility flag.

#### 2. `ilp_comparison`
Present only with `--ilp`, in non-cyclic mode:
* `ilp_makespan_ms`: Best makespan the solver found.
* `ilp_proven_optimal`: `true` only if the solver proved it optimal. If `false`, the solver hit its time limit.
* `compared_packets`: Number of packets in the last Phase 1 run, the set the solver compares against.
* `approx_machine_makespan_ms`: Machine load makespan achieved by the 2-approximation algorithm.
* `timeline_makespan_ms`: Calendar finish span of the schedule.
* `empirical_approx_ratio`: `C_max_mach / ilp_makespan_ms`.
* `ratio_at_most_2`: Whether this ratio is ≤ 2. It can be below the true ratio if `ilp_proven_optimal` is `false`.

#### 3. `per_sf`
Breakdown across spreading factors SF7 through SF12:
* `num_packets`: Count of packets scheduled on this spreading factor.
* `total_airtime_ms`: Cumulative transmission airtime consumed.
* `avg_toa_ms`: Average packet airtime on this SF.

For every policy, `feasible` means all offered packets were admitted. The cyclic result reports the busiest machine across the horizon in `machine_makespan_ms` and the busiest machine in any single frame in `peak_frame_machine_load_ms`.

#### 4. `per_channel`
Breakdown across frequency channels CH0 through CH7:
* `num_packets`: Count of packets assigned to this RF channel.
* `total_airtime_ms`: Total airtime scheduled on this channel.
* `utilisation_pct`: Fraction of the horizon when at least one SF was transmitting on this channel, in percent. `busy_time_ms` counts the union of intervals. `receiver_work_pct` counts overlapping SF airtime separately and can exceed 100%.

#### 5. `per_machine`
Fine-grained load distribution for all m = 48 logical machines (`SF7_CH0` to `SF12_CH7`):
* `machine_id`: Integer machine index.
* `num_packets`: Packets assigned to this specific machine.
* `total_airtime_ms`: Cumulative airtime on this machine.
* `utilisation_pct`: Duty cycle utilization of this machine.

#### 6. `demod_profile`
Gateway concurrent demodulation analysis:
* `max_concurrent`: Peak observed concurrent demodulations across [0, H].
* `limit`: Configured limit.
* `within_limit`: Whether the peak is within the limit.

#### 7. `dropped_packets_detail`
Exhaustive forensic record of every dropped packet, listing:
* `packet_id`: Unique identifier.
* `device_id`: Generating device identifier.
* `release_time_ms`: Packet release instant.
* `deadline_ms`: Absolute deadline.
* `priority`: Criticality level.

#### 8. `energy`
The same metrics as `energy_stats` in the schedule file.

#### 9. `cyclic_executive`, `per_cycle_summary`, `recovered_packet_ids`
Present only in cyclic mode: carryover totals, one record per minor cycle, and rescued packet IDs.

#### 10. `timing`
Wall-clock profiling for simulation stages:
* `toa_computation_s`: Time taken to build the n × m airtime matrix.
* `scheduling_s`: Time taken to execute Phase 1, Phase 2, and Phase 3.

---

## 4. Terminal Console Output

When running `main.py --ilp`, the scheduler produces structured console output (shortened):

```text
[Traffic Generation]
  End devices    : 50
  Total packets  : 224
  Machines       : 48

[ToA Matrix]  (224 × 48)
  Min ToA  : 62 ms
  Max ToA  : 988 ms
  Mean ToA : 149.1 ms

[Scheduling] Running LoRaWAN Hypercycle Scheduler...
  Feasible     : True
  Scheduled    : 224/224
  Dropped      : 0
  Makespan     : 90150 ms
  w* (approx)  : 1075
  Energy Opt   : 88 downshifts, 11 same-SF rebalances, 1456.8 mJ saved (19.8% reduction)

[Validation]
  Per-channel non-preemption : OK
  Release + deadline + once  : OK
  Max concurrent demod       : 8/8
  Demod limit OK             : True
```

---

## 5. Schedule Validity and System Invariants

With `check_invariants` on, the schedule is checked against the first three invariants below. The fourth comes from the algorithm and is checked by tests.

### 1. Per-Channel Non-Preemption Invariant
No two packets assigned to the same machine M_j = <SF_j, CH_j> may overlap in time:
```
For all i ≠ k with alpha(i) = alpha(k) = j:  [s_i, f_i) ∩ [s_k, f_k) = empty
```

### 2. Real-Time Deadline Compliance Invariant
Every scheduled packet must finish transmission on or before its absolute deadline:
```
For all i in J_sched:  s_i ≥ r_i  and  f_i ≤ D_i
```

### 3. Gateway Demodulation Capacity Invariant
Across all m = 48 logical channels, the instantaneous number of active demodulations Omega(t) must never exceed the modem hardware capacity (N_demod_max = 8):
```
For all t in [0, H]:  Omega(t) ≤ 8
```
Enforced at placement by a lazy-propagated Segment Tree, and re-checked afterwards by an event sweep.

### 4. Approximation Guarantee Invariant
The machine load must not exceed 2w*, and w* ≤ OPT of the packets in the last Phase 1 run:
```
C_max_mach ≤ 2w* ≤ 2 · OPT(J_P1)
```
Default run: 2,145 ≤ 2 × 1,075. On random small instances, `tests/test_scheduler.py` checks this against exhaustive search.

---

## 6. Metric Interpretation: Machine Load vs. Timeline Span

It is essential to understand the distinction between the two makespan definitions reported by the simulation:

```text
Timeline Span:         |--- Packet 1 ---| ... [idle] ... |--- Last packet ---|   -> 90,150 ms
(Calendar hypercycle)  0                                                H = 100,000 ms

Machine Load Makespan: |== Pkt ==|== Pkt ==| ... |== Pkt ==|                     -> 2,145 ms
(Accumulated airtime)  0                          busiest machine
```

* **Machine Load Makespan (C_max_mach = 2,145 ms):**
  The total airtime on the busiest machine. The 2-approximation applies to this metric. Binary search shows OPT ≥ w* = 1,075 ms, and a separate counting certificate gives exact OPT = 1,238 ms for this matrix.
* **Timeline Calendar Span (C_max_time = 90,150 ms):**
  The latest finish time in the 100-second hypercycle. Packets are released throughout the hypercycle, for example at t = 90 s, so the last ones finish near 90 s.
