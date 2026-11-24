# Baseline Algorithms & Evaluation Framework

## Baseline Algorithms (baselines.py)

### 1. Random Assignment
- **Strategy**: Each job picks a uniformly random feasible machine
- **Complexity**: O(n)
- **Guarantee**: None — can be arbitrarily bad
- **Relevance**: The machine choice an uncoordinated network would make. Measures load only, with no collision model

### 2. Greedy Least-Loaded (List Scheduling)
- **Reference**: Graham (1966), "Bounds for certain multiprocessor anomalies"
- **Strategy**: Process jobs in order; assign each to the feasible machine with lowest resulting load
- **Complexity**: O(n·m)
- **Guarantee**: 2-approx on **identical** machines; **no guarantee on unrelated** machines

### 3. Min-Min Heuristic
- **Reference**: Ibarra & Kim (1977), "Heuristic algorithms for scheduling independent tasks on nonidentical processors"
- **Strategy**: Iteratively select the unassigned job with the SMALLEST minimum completion time; assign to its best machine
- **Complexity**: O(n²·m) with heap optimisation
- **Intuition**: Place easy jobs first to leave room for hard ones
- **Weakness**: Large bottleneck jobs placed last when machines are loaded

### 4. Max-Min Heuristic
- **Reference**: Ibarra & Kim (1977)
- **Strategy**: Iteratively select the unassigned job with the LARGEST minimum completion time; assign to its best machine
- **Complexity**: O(n²·m) with heap optimisation
- **Intuition**: Place hard jobs first on empty machines; small jobs fill gaps
- **Strength**: Best heuristic on most instances measured here

---

## Physical Deadline-Constrained Baselines (5 Baselines)

In addition to classical $R \parallel C_{\max}$ heuristics, we benchmark against 5 physical deadline-constrained baseline algorithms that strictly enforce:
1. Release constraints: $s_i \ge r_i$
2. Hard deadlines: $f_i \le D_i$
3. Per-channel non-preemption
4. Gateway demodulator concurrency limit: $\Omega(t) \le 8$ at every microsecond (tracked via segment tree)

| # | Baseline Algorithm | Logic |
|---|---|---|
| 1 | **First-Fit (FF-Deadline)** | Arrival-order placement onto first available machine meeting $f_i \le D_i$. |
| 2 | **Earliest Deadline First (EDF)** | Deadline-ascending sort, commits to earliest completing machine. |
| 3 | **Largest Time First (LTF / LPT)** | Airtime-descending sort ($p_{\max} \to p_{\min}$); packs bottleneck jobs first. |
| 4 | **Shortest Time First (STF / SPT)** | Airtime-ascending sort ($p_{\min} \to p_{\max}$); maximizes low-SF throughput. |
| 5 | **Smallest SF First (SF-Greedy)** | Restricts search order strictly to SF7 $\to$ SF12 machines in ascending order. |

*(Note: The 6th baseline, Least Laxity First, was removed to maintain a focused 5-baseline evaluation suite).*

---

## Incremental frame admission

For each trial set let $a_i=\min_j p_{ij}$ and $L=\max(\max_i a_i,\lceil\sum_i a_i/m\rceil)$. Every assignment spends at least $a_i$ on packet $i$, so $L\leq\mathrm{OPT}$ for the machine-load objective.

The fast path processes packets in deadline order. It chooses a finite machine option with duration at most $L$ and resulting load at most $2L$. The start is the latest of release, machine availability and earliest receiver availability. The finish must fit both the packet deadline and the frame. With energy enabled, the first preference among eligible placements is lower modeled energy. The scheduler keeps the complete placement as the admission witness.

Inductively each appended interval respects its time window and starts after the previous use of both resources. Each receiver lane serves one packet at a time, so occupancy stays within the configured limit. The load check gives $C_{\max}^{\mathrm{mach}}\leq 2L\leq 2\mathrm{OPT}$ on this trial set. When construction fails, the scheduler tries the full packing algorithm and retains the previous successful schedule if the new candidate is deferred or dropped.

Three packets of 4 ms restricted to one of three machines illustrate the error in the former rule. With release zero, deadline and frame length 10 ms, and three receivers, $L=4$ ms. The former test accepted because $2L=8$ ms, although the only usable machine needs 12 ms. Gairing et al., Theorem 3.4, bounds assignment load against the optimum. It supplies no deadline admission test.

## Evaluation Results

### Benchmark A: Full Workload (`run_baseline_comparison.py`, n=224, m=48)


The eligible-set bound is 1,237 ms. A counting proof and matching assignment give the exact optimum of 1,238 ms (upper_bound_proof.md, §12).

| Algorithm | Machine load (ms) | Load / exact OPT | Modeled energy (mJ) | Time (s) |
|---|---:|---:|---:|---:|
| 2-Approx (Ours) | 2,145 | 1.733 | 5,894.3 | 0.4559 |
| Max-Min | 1,323 | 1.069 | 7,355.3 | 0.0285 |
| Greedy Least-Loaded | 1,338 | 1.081 | 7,458.1 | 0.0007 |
| Min-Min | 1,452 | 1.173 | 7,440.7 | 0.0377 |
| Random Assignment | 2,532 | 2.045 | 6,631.9 | 0.0035 |

The heuristics have the lower makespan on this instance. The 2-approximation offers a worst-case guarantee and uses the least energy.

### Benchmark B: End-to-End (`main.py`)

| Metric | Period mode (default) | Slack mode |
|---|:---:|:---:|
| Packets Scheduled | 224 / 224 | 80 / 224 |
| Machine Load Makespan | 2,145 ms | 848 ms |
| Timeline Calendar Span | 90,150 ms | 90,088 ms |
| Concurrent Demodulations | 8 / 8 | 8 / 8 |

---

## Stress Testing (run_stress_test.py)

5 suites, with ratios against a proven lower bound on OPT (LB). See `baseline_comparison.md` §6 for all tables.

| Algorithm | Lowest Ratio | Highest Ratio | Guarantee |
|---|:---:|:---:|:---:|
| **2-Approx (Ours)** | 1.00× | 2.00× | **≤ 2 × OPT** |
| Greedy Least-Loaded | 1.00× | 1.99× | None relied on here |
| Min-Min | 1.12× | 1.99× | None relied on here |
| Max-Min | 1.00× | 1.39× | None relied on here |
| Random Assignment | 1.47× | 5.40× | None |

- **Suite 2 (Graham)**: Greedy and Min-Min approach 2 - 1/m; Max-Min finds OPT.
- **Suite 3 and 5**: Greedy and Min-Min stay below 2× LB; the 2-approximation is closer to LB on these.
- **Suite 1 and 4**: Heuristics are close to or better than the 2-approximation.

---

## Large-Scale Simulation (simulate_scaling.py)

- 12 problem sizes from n=100 to n=6,000 (partial run, stopped by low memory), 10 seeded trials each
- A load-balancing stress model, without deadlines, demod limit or duty cycle

At n = 6,000: 2-approximation 110,707 ms, Max-Min 67,486 ms, Random 750,108 ms. See `simulation_report.md`.

---

## Exact Solvers (validator/)

### ILP Solver (`ilp_solver.py`)
- Uses PuLP with an available backend (CBC bundled in PuLP 2.x; HiGHS via `highspy`)
- Formulation: min C_max, s.t. ∑_j x_ij = 1, ∑_i p_ij·x_ij ≤ C_max
- Falls back to pure Python B&B if no solver is found
- Returns `proven`. On the 224-packet benchmark, HiGHS finds 1,240 ms but does not prove it in 60 s

### Branch-and-Bound (`bruteforce_comparator.py`)
- **Naive brute force**: Exhaustive enumeration (ground truth on small instances)
- **B&B**: LPT-seeded with symmetry breaking (column signature pruning). Returns `proven=False` on a time limit
- **Randomised check**: 25 trials confirming B&B matches naive
- **Lower bound**: LB = max(max_i a_i, forced load per machine, ceil(∑ a_i / ∑_j r_j)), with a_i = min_j P_ij and r_j = max_i a_i / P_ij. See `upper_bound_proof.md` §10

---

## Plotting Scripts

### `plot_scaling_results.py`
Generates 5 publication-quality figures:
1. `makespan_scaling.png` — all 5 algorithms
2. `makespan_zoom_scaling.png` — 4 coordinated algorithms
3. `ratio_scaling.png` — ratio to a proven lower bound on OPT
4. `runtime_scaling.png` — execution time (log-log)
5. `simulation_dashboard.png` — 2×2 comprehensive dashboard

### `plot_stress_test.py`
Generates 2 bar charts of ratio to the lower bound:
1. `adversarial_min_min_failure.png` — Suite 3 results
2. `adversarial_unrelated_failure.png` — Suite 5 results

