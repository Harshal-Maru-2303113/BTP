# LoRaWAN Hypercycle Scheduler — BTP Project

A combinatorial 2-approximation framework for real-time packet scheduling in LoRaWAN networks. Implements the Gairing–Monien–Woclaw (2007) algorithm adapted to LoRaWAN's physical-layer constraints: multi-SF/multi-channel machines, gateway demodulation limits, and harmonic periodic traffic.

## Running the professor’s single-gateway study

`professor_baseline.py` runs the slotted frame model. The default `main.py` workflow below uses PHY airtimes and its own traffic configuration. From the repository root, install the packages in `requirements.txt`, then run a case with either observation horizon.

```bash
python professor_baseline.py --nodes 100 --seed 17 --fault-seed 17 --alpha 0.2 --frames 100
python professor_baseline.py --nodes 100 --seed 17 --fault-seed 17 --alpha 0.2 --period-grid five-period --full-hyperperiod
```

The first command samples legal integer periods through 1,000 seconds. A miss during observation establishes a failure for that case. A miss-free prefix leaves full-cycle success open. The second command schedules every release in the sampled workload’s exact hyperperiod.

| Experiment | Entry point |
|---|---|
| Population and minimum-SF shift | `benchmark_professor_nodes.py`, `benchmark_professor_rho.py` |
| Gateway concurrency and injected interference | `benchmark_professor_concurrency.py`, `benchmark_professor_faults.py` |
| Retry windows and radio energy | `benchmark_professor_energy.py` (0, 5, 10 and 15 seconds) |
| Period grid and observation horizon | `benchmark_professor_hyperperiod.py` |

Saved case results, the SF4 ACK assumption, and utilization band definitions are in the [hyperperiod study](output/professor_hyperperiod.md). The [unrestricted-period cases](output/professor_unrestricted_cases.csv) record the primary experiment.

## Problem

Schedule **n** real-time LoRa packets across **m = N_ch × N_sf** logical machines (channel × spreading factor pairs) to minimise the maximum machine load (makespan), subject to:

- **Unrelated processing times** — Time-on-Air depends on (payload + 13-byte LoRaWAN header, SF) via the Semtech SX1276 formula
- **Deadline constraints** — each packet must finish before its deadline
- **Non-preemption** — no two transmissions overlap on the same (SF, channel) pair
- **Gateway demodulation limit** — at most 8 concurrent transmissions network-wide (configurable)
- **Duty cycle** — a device may use a machine only if ToA ≤ 1% of its period (EU868 868.0–868.6 MHz, configurable)

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                        main.py                          │
│  Orchestrates: Config → Generate → Schedule → Validate  │
└──────┬──────────────┬───────────────┬───────────────────┘
       │              │               │
       ▼              ▼               ▼
 ┌───────────┐ ┌─────────────┐ ┌──────────────┐
 │ config_   │ │ packet_     │ │ lorawan_     │
 │ loader.py │ │ generator.py│ │ toa.py       │
 │           │ │             │ │ ToA formula  │
 └───────────┘ └─────────────┘ │ + cost matrix│
                               └──────────────┘
       ┌────────────────────────────────────────────────────────┐
       │             scheduler/lorawan_scheduler.py             │
       │  Phase 1: 2-Approx Makespan (below)                    │
       │  Phase 1.5: Greedy Energy Downshifting (Algorithm 4)  │
       │  Phase 2: EDF Timeline + Demod Check + Repair          │
       │  Phase 3: Priority-Based Dropping                       │
       │                                                        │
       │       scheduler/cyclic_hypercycle_wrapper.py           │
       │  Hierarchical Cyclic Executive & Carryover Buffer      │
       └──────┬─────────────────────────────────────────────────┘
              │
       ┌──────▼──────────────────────────┐
       │      approximation/             │
       │  binary_search.py  — outer loop │
       │  truemper.py       — Algorithm 2│
       │  blocking_flow.py  — Algorithm 1│
       │  graph_utils.py    — Dijkstra,  │
       │                      BFS, loads │
       └─────────────────────────────────┘
       ┌─────────────────────────────────┐
       │      validator/                 │
       │  invariant_checker.py           │
       │  ilp_solver.py (PuLP / B&B)     │
       │  bruteforce_comparator.py       │
       └─────────────────────────────────┘
```

## Algorithm

### Phase 1 — Makespan Minimisation (2-Approximation)

Binary search over candidate makespan `w`, calling **Unsplittable-Truemper** at each step:

1. Compute shortest-path distances via Dijkstra on the residual network with reduced costs
2. Build the admissible subgraph (zero reduced-cost edges)
3. Run **Unsplittable-Blocking-Flow** to push jobs from overloaded machines (M⁺) to underloaded machines (M⁻) along helpful paths
4. Update node potentials and repeat

**Guarantee:** The returned assignment has `max_load ≤ 2 · w* ≤ 2 · OPT`, where OPT covers the packets of the last Phase 1 run. Dropping packets later can lower OPT, so the bound does not apply to OPT of the scheduled subset alone.

### Phase 2 — EDF Timeline Construction

Per-machine non-preemptive Earliest Deadline First placement with a **segment tree** tracking global demodulation occupancy. If the demod limit is reached, the start time jumps past the full slot. A packet that cannot meet its deadline on its machine moves to another machine that keeps `P ≤ w*` and `load ≤ min(2w*, H)`.

### Phase 3 — Priority-Based Dropping & Incremental Cyclic Executive

- **Zero Priority Escalation for Carryover Packets:** Carryover packets deferred to subsequent cycles retain their original priority (`carryover_priority_boost = 0.0`), preventing priority distortion or starvation of newly released urgent alarms.
- **Incremental Per-Cycle Schedulability Loop with APR Check:**
  1. For each minor cycle $k \in \{0, \dots, K-1\}$, candidate messages $\mathcal{M} = \text{pending carryover} \cup \text{new arrivals}$, sorted ascending by deadline.
  2. For each message $J_i \in \mathcal{M}$:
     - Try a constructive schedule for the trial set. On failure, run full packing. Keep the latest complete schedule. Defer a rejected packet only while its deadline and hop budget permit.

## Admission and its proof

For each trial set let $a_i=\min_j p_{ij}$ and $L=\max(\max_i a_i,\lceil\sum_i a_i/m\rceil)$. Every assignment spends at least $a_i$ on packet $i$, so $L\leq\mathrm{OPT}$ for the machine-load objective.

The fast path processes packets in deadline order. It chooses a finite machine option with duration at most $L$ and resulting load at most $2L$. The start is the latest of release, machine availability and earliest receiver availability. The finish must fit both the packet deadline and the frame. With energy enabled, the first preference among eligible placements is lower modeled energy. The scheduler keeps the complete placement as the admission witness.

Inductively each appended interval respects its time window and starts after the previous use of both resources. Each receiver lane serves one packet at a time, so occupancy stays within the configured limit. The load check gives $C_{\max}^{\mathrm{mach}}\leq 2L\leq 2\mathrm{OPT}$ on this trial set. When construction fails, the scheduler tries the full packing algorithm and retains the previous successful schedule if the new candidate is deferred or dropped.

Three packets of 4 ms restricted to one of three machines illustrate the error in the former rule. With release zero, deadline and frame length 10 ms, and three receivers, $L=4$ ms. The former test accepted because $2L=8$ ms, although the only usable machine needs 12 ms. Gairing et al., Theorem 3.4, bounds assignment load against the optimum. It supplies no deadline admission test.

## Baseline Comparison: 5 Physical Deadline-Constrained Algorithms

We evaluate our Cyclic APR-Packing Scheduler against **5 physical deadline-constrained baselines**, all enforcing identical LoRaWAN invariants: release times $s_i \ge r_i$, deadlines $f_i \le D_i$, per-channel non-preemption, and continuous gateway demodulator limit $\Omega(t) \le 8$:

| # | Baseline Algorithm | Category | Scheduling Logic |
|:---:|:---|:---|:---|
| 1 | **First-Fit (FF-Deadline)** | Standard Greedy | Schedules packets in arrival order to the first available channel/slot meeting deadline. |
| 2 | **Earliest Deadline First (EDF)** | Real-Time Priority | Sorts packets ascending by deadline $D_i$; commits to earliest completing machine. |
| 3 | **Largest Time First (LTF / LPT)** | Airtime-Aware (Longest) | Sorts descending by ToA ($p_{\max} \to p_{\min}$); packs bottleneck packets first. |
| 4 | **Shortest Time First (STF / SPT)** | Throughput-Maximizing | Sorts ascending by ToA ($p_{\min} \to p_{\max}$); packs short SF7 packets first. |
| 5 | **Smallest SF First (SF-Greedy)** | Energy-Aware | Constrains search space strictly to SF7 $\to$ SF12 in ascending order. |

### Evaluation Results ($n=224$ packets, $m=48$ machines, $H=100\text{ s}$)

| Algorithm | PDR (%) | Sched / Total | Makespan (ms) | Energy (mJ) | Time (s) |
|:---|:---:|:---:|:---:|:---:|:---:|
| **Ours (Cyclic APR-Packing)** | **100.0%** | **224 / 224** | **90,124** | **5,893.6** | **1.1324** |
| First-Fit (FF-Deadline) | 100.0% | 224 / 224 | 90,692 | 5,819.6 | 0.0051 |
| Earliest Deadline First (EDF) | 100.0% | 224 / 224 | 90,150 | 5,819.6 | 0.0197 |
| Largest Time First (LTF / LPT) | 100.0% | 224 / 224 | 90,124 | 5,819.6 | 0.0156 |
| Shortest Time First (STF / SPT) | 100.0% | 224 / 224 | 90,150 | 5,819.6 | 0.0163 |
| Smallest SF First (SF-Greedy) | 100.0% | 224 / 224 | 90,692 | 5,819.6 | 0.0040 |

Of 224 periodic admission attempts, 152 used a constructive schedule and 72 invoked full packing. In the tight-deadline run at the same device count, the scheduler delivered 136 of 224 packets (60.71%). EDF delivered the same count with the same modeled energy. Runtime is a host measurement. These experiments measure scheduled packets and modeled energy. They do not measure radio reception or battery lifetime.

## Stress tests at 10,000 packets

[Comparison across traffic configurations, critical packet admissions, runtime and frame sizes](deadline_stress_study.md).

## Quick Start

### Prerequisites

- Python 3.14 was used for the current test suite.
- No external packages required for core simulation
- `pip install -r requirements.txt` for tests, plots and the ILP comparison. PuLP needs a solver: PuLP 2.x bundles CBC, and PuLP 4.x needs one installed, such as `pip install highspy`. Without a solver, the code falls back to branch-and-bound.

### Run the Simulation

```bash
# Standard hypercycle scheduling
python main.py

# Cyclic Executive mode (minor cycles tau=10s under major H=100s + carryover buffer)
python main.py --cyclic

# Proven lower bound on OPT against H, without scheduling
python main.py --certify
```

### Run with ILP Comparison (30 s limit; reports whether optimality was proven)

```bash
python main.py --ilp
```

### Run Tests

```bash
python -m pytest tests/ -v
```

### Run Bruteforce Verification

```bash
python -m validator.bruteforce_comparator
```

## Configuration

All parameters are in [`config.json`](config.json):

| Parameter | Default | Description |
|---|---|---|
| `num_channels` | 8 | Number of orthogonal LoRa channels |
| `spreading_factors` | [7–12] | Available spreading factors |
| `hypercycle_duration_s` | 100 | Hypercycle duration in seconds |
| `duty_cycle_limit` | 0.01 | Max ToA / period per device; `null` disables |
| `max_concurrent_demodulations` | 8 | Gateway demod limit |
| `num_end_devices` | 50 | Number of end devices |
| `deadline_mode` | "period" | `"period"`: deadline = release + period. `"slack"`: deadline = release + `deadline_slack_factor` × min_ToA |
| `deadline_slack_factor` | 1.5 | Used only in `"slack"` mode |
| `toa_mode` | "real" | "real" (Semtech formula) or "synthetic" |

## Results (Default Configuration)

| Metric | Period mode (default) | Slack mode |
|---|---|---|
| Total packets | 224 | 224 |
| Scheduled | 224 (100%) | 80 (35.7%) |
| Dropped | 0 | 144 (64.3%) |
| Timeline span | 90,150 ms / 100,000 ms | 90,088 ms / 100,000 ms |
| Machine load makespan | 2,145 ms | 848 ms |
| w* (OPT ≥ w*) on all 224 packets | 1,075 ms | 1,075 ms |
| Max concurrent demod | 8/8 | 8/8 |

The exact machine-load optimum for all 224 packets is **1,238 ms**. The monolithic scheduler uses 2,145 ms on its busiest machine, a ratio of **1.733**. Section 12 gives the counting lower bound and a matching assignment. [Proof and reproducible certificate](upper_bound_proof.md#12-exact-benchmark-optimum)

## Project Structure

```
BTP/
├── config.json                  # Simulation parameters
├── main.py                      # Entry point (--cyclic, --certify, --ilp)
├── config_loader.py             # Config parsing and validation
├── data_structures.py           # Packet, Machine, ScheduleResult, CyclicScheduleResult
├── lorawan_toa.py               # Semtech SX1276 ToA formula + cost matrix
├── lorawan_energy.py            # Casals et al. Class A multi-state radio energy model
├── packet_generator.py          # Harmonic periodic traffic generation
├── segment_tree.py              # Lazy-propagation max segment tree
├── stats.py                     # Per-SF, per-channel, aggregate metrics
├── output_writer.py             # JSON output
├── scheduler/
│   ├── lorawan_scheduler.py     # Algorithm 3: full scheduling pipeline
│   ├── energy_optimizer.py      # Algorithm 4: capacity-constrained downshifting
│   └── cyclic_hypercycle_wrapper.py # Hierarchical Cyclic Executive & carryover buffer
├── approximation/
│   ├── binary_search.py         # Outer binary search over w
│   ├── truemper.py              # Algorithm 2: Unsplittable-Truemper
│   ├── blocking_flow.py         # Algorithm 1: Unsplittable-Blocking-Flow
│   └── graph_utils.py           # Dijkstra, BFS, admissible graph
├── validator/
│   ├── invariant_checker.py     # Schedule validity checks
│   ├── feasibility_certificate.py # Proven lower bound on OPT against H
│   ├── ilp_solver.py            # PuLP ILP solver with B&B fallback, reports proven or not
│   └── bruteforce_comparator.py # B&B, naive brute force, lower bound
├── tests/                       # Scheduler, frame model and CLI regression tests
├── professor_baseline.py        # Single-gateway slotted frame simulation
├── main.tex, presentation.tex   # Editable thesis and slides
└── output/
    ├── comprehensive_evaluation_dashboard.png # Full multi-metric evaluation
    ├── apr_shortcircuit_efficiency.png        # constructive admission frequency
    ├── deadline_baselines_pdr_comparison.png   # PDR vs. 5 baselines
    ├── deadline_baselines_energy_comparison.png# Energy vs. 5 baselines
    ├── schedule.json                          # Generated schedule
    └── stats.json                             # Generated statistics
```

## Core References

- **M. Gairing, B. Monien, A. Woclaw (2007)**: *"A faster combinatorial approximation algorithm for scheduling unrelated parallel machines"*, Theoretical Computer Science, 380(1-2), pp. 87–99. *(Our combinatorial packing solver)*.
- **J. K. Lenstra, D. B. Shmoys, É. Tardos (1990)**: *"Approximation algorithms for scheduling unrelated parallel machines"*, Mathematical Programming, 46(1-3), pp. 259–271. *(LP-based machine-load approximation)*.
- **C. N. Potts (1985)**: *"Analysis of a linear programming heuristic for scheduling unrelated parallel machines"*, Discrete Applied Mathematics, 10(2), pp. 155–164. *(Theoretical lower bound formulation)*.
- **L. Casals, B. Mir, R. Vidal, C. Gomez (2017)**: *"Modeling the Energy Performance of LoRaWAN"*, Sensors, 17(10), 2364. *(Phase 1.5 radio energy model)*.
- **Semtech**: *"LoRa Modem Designer's Guide"*, AN1200.13, §4.1 (SX1276 ToA closed-form formula).



## Baseline Comparison and Stress Testing

We evaluate the combinatorial 2-approximation against four standard baseline heuristics from the scheduling literature:
1. **Random Assignment** — Random feasible machine. Measures load only; it has no collision model
2. **Greedy Least-Loaded** — Earliest completion in input order, after Graham (1966) list scheduling
3. **Min-Min Heuristic** — Ibarra & Kim (1977)
4. **Max-Min Heuristic** — Ibarra & Kim (1977)

### Running Comparisons

```bash
# Run baseline comparison on the default benchmark instance
python run_baseline_comparison.py

# Run with ILP solver comparison
python run_baseline_comparison.py --ilp

# Run multi-suite stress testing across 5 adversarial benchmark suites
python run_stress_test.py
```

### Deliverable Documents

- [Thesis and slide sources](repo_docs/12_THESIS_AND_DELIVERABLES.md) and local PDF build commands.
- `upper_bound_proof.md`: Derivation of the 2-approximation upper bound based on Gairing et al. (2007).
- `baseline_comparison.md`: Detailed baseline analysis and 5-suite stress test results.
- `input.md`: System input and configuration guide.
- `output.md`: Output specifications and metric verification guide.


