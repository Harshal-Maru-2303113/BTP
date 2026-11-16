# Baseline Algorithm Comparison — LoRaWAN Hypercycle Scheduler

**Project:** BTP — A Combinatorial Approximation Framework for Real-Time Packet Scheduling in LoRaWAN Networks

---

## 1. What Are Baselines and Why Compare?

A **baseline** is a well-known, simpler algorithm applied to the **exact same problem instance** to provide a reference point. Baselines answer three critical questions:

1. **Is the complexity justified?** Does the 2-approximation's flow-network machinery provide measurable benefits over simple heuristics?
2. **How much better/worse?** Concrete numerical comparison instead of vague claims.
3. **What do we trade?** The 2-approximation offers a **provable worst-case guarantee** that no heuristic can match — but at what cost?

---

## 2. Baseline Algorithms

### 2.1 Random Assignment

| Property | Detail |
|---|---|
| **Reference** | Standard baseline: the machine choice an uncoordinated network would make |
| **Strategy** | Each packet picks a uniformly random feasible machine |
| **Complexity** | O(n) |
| **Guarantee** | **None** — can be arbitrarily bad |
| **Relevance** | Measures load only. It does not model ALOHA collisions or retransmissions |

**Algorithm:**
```
for each job i:
    pick random j from {j : p_ij < INF}
    assign i → j
```

**When it fails:** Random assignment ignores load, and it often picks a slow SF that the duty-cycle rule still allows.

---

### 2.2 Greedy Least-Loaded (List Scheduling)

| Property | Detail |
|---|---|
| **Reference** | Graham, R.L. *"Bounds for certain multiprocessor anomalies"*, Bell System Technical Journal 45, **1966**, pp. 1563–1581 |
| **Strategy** | For each job (in arrival order), assign it to the feasible machine that minimizes the resulting completion time |
| **Complexity** | O(n · m) |
| **Guarantee** | **2-approximation on identical machines** (Graham 1966); none relied on here for unrelated machines |
| **Also known as** | List Scheduling, Greedy Load Balancing |

**Algorithm:**
```
loads[j] ← 0 for all j
for each job i:
    j* ← argmin_{j : p_ij < INF} (loads[j] + p_ij)
    assign i → j*
    loads[j*] += p_{i,j*}
```

**Strength:** Extremely fast (O(n · m)), simple to implement, and performs surprisingly well when machines are similar.

**Weakness:** Order-dependent — the result changes if you process packets in a different order. On unrelated machines (where ToA varies by about 24× across SFs), it can make poor early decisions that cascade.

---

### 2.3 Min-Min Heuristic

| Property | Detail |
|---|---|
| **Reference** | Ibarra, O.H. & Kim, C.E. *"Heuristic algorithms for scheduling independent tasks on nonidentical processors"*, Journal of the ACM **24(2)**, 1977, pp. 280–289 |
| **Also cited in** | Braun et al. *"A comparison of eleven static heuristics for mapping independent tasks onto heterogeneous distributed computing systems"*, JPDC **61(6)**, 2001, pp. 810–837 |
| **Strategy** | Iteratively selects the unassigned job with the **smallest** minimum completion time (easiest job) and assigns it to its best machine |
| **Complexity** | O(n² · m) |
| **Guarantee** | None relied on here |

**Algorithm:**
```
while unassigned jobs remain:
    for each unassigned job i:
        MCT(i) ← min_j (loads[j] + p_ij)     // minimum completion time
        best_machine(i) ← argmin_j (loads[j] + p_ij)
    
    i* ← argmin_i MCT(i)                      // easiest job overall
    assign i* → best_machine(i*)
    loads[best_machine(i*)] += p_{i*, best_machine(i*)}
```

**Intuition:** By placing easy jobs first, Min-Min hopes to leave room for harder jobs later. This works well when there are many small jobs that can "fill gaps."

**Weakness:** If a few very large jobs exist, they get placed last when all machines are already loaded, potentially creating a bottleneck.

---

### 2.4 Max-Min Heuristic

| Property | Detail |
|---|---|
| **Reference** | Ibarra, O.H. & Kim, C.E. *"Heuristic algorithms for scheduling independent tasks on nonidentical processors"*, Journal of the ACM **24(2)**, 1977, pp. 280–289 |
| **Strategy** | Iteratively selects the unassigned job with the **largest** minimum completion time (hardest job) and assigns it to its best machine |
| **Complexity** | O(n² · m) |
| **Guarantee** | None relied on here |

**Algorithm:**
```
while unassigned jobs remain:
    for each unassigned job i:
        MCT(i) ← min_j (loads[j] + p_ij)
        best_machine(i) ← argmin_j (loads[j] + p_ij)
    
    i* ← argmax_i MCT(i)                      // HARDEST job overall
    assign i* → best_machine(i*)
    loads[best_machine(i*)] += p_{i*, best_machine(i*)}
```

**Intuition:** By placing the hardest jobs first (when machines are still empty), Max-Min avoids the worst-case bottleneck. Small jobs can later "fill in" around the large ones.

**Strength:** The best heuristic on most instances measured below.

---

## 3. Our Algorithm: Combinatorial 2-Approximation

| Property | Detail |
|---|---|
| **Reference** | Gairing, M., Monien, B., Woclaw, A. *"A faster combinatorial approximation algorithm for scheduling unrelated parallel machines"*, Theoretical Computer Science **380**, 2007, pp. 87–99 |
| **Based on** | Truemper's logarithmic transformation + Primal-Dual minimum cost flow |
| **Strategy** | Binary search over makespan w; for each w, uses shortest-path Dijkstra + unsplittable blocking flows to push jobs from overloaded to underloaded machines |
| **Complexity** | O(m² · A · log m · log(n · U)) |
| **Guarantee** | **2-approximation:** C_max ≤ 2 · OPT, for the packets of the Phase 1 run |

This is the only algorithm in this comparison with a constant-factor worst-case guarantee that we rely on. Lenstra, Shmoys & Tardos (1990) proved that no polynomial-time algorithm can achieve a ratio better than 3/2 unless P = NP.

---

## 4. Empirical Comparison Results

### 4.1 Instance Configuration

| Parameter | Value |
|---|---|
| Packets (n) | 224 |
| Machines (m) | 48 (8 channels × 6 SFs) |
| Hypercycle (H) | 100,000 ms |
| ToA range (usable entries) | [62, 988] ms |
| Mean ToA | 149.1 ms |
| Proven lower bound on OPT (LB) | **1,053 ms** |
| Best ILP solution found | **1,240 ms**, not proven optimal (HiGHS, 30 s and 60 s runs) |

So OPT is in [1,053, 1,240] ms.

### 4.2 Results Table

| Algorithm | Makespan (ms) | vs Best Known | vs LB | Guarantee | Energy (mJ) | Time (s) |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **2-Approx (Ours)** | 2,105 | 1.698 | 1.999 | ≤ 2 × OPT | 5,922.7 | 0.590 |
| Max-Min | 1,323 | 1.067 | 1.256 | None | 7,355.3 | 0.137 |
| Greedy Least-Loaded | 1,338 | 1.079 | 1.271 | None | 7,458.1 | 0.002 |
| Min-Min | 1,452 | 1.171 | 1.379 | None | 7,440.7 | 0.134 |
| Random Assignment | 2,532 | 2.042 | 2.405 | None | 6,631.9 | 0.013 |

Random Assignment averages 2,221 ms over 10 seeds.

---

## 5. Analysis

> [!IMPORTANT]
> On this benchmark, all three heuristics have a lower makespan than the 2-approximation. Max-Min reaches 1,323 ms against 2,105 ms.

Why this happens:

- **The algorithm stops at 2w\*.** Binary search finds the smallest w for which all loads are at most 2w, and the algorithm stops as soon as that holds. So its load usually lands close to 2w\*, as Suite 1 shows, even when a better assignment exists.
- **It favours fast machines.** Each job starts on its fastest machine, and only moves if a machine is overloaded. That concentrates load on low SFs, which raises the makespan and lowers energy.

What the algorithm offers instead:

1. **A guarantee.** Load never exceeds 2 × OPT, and each run gives a proven lower bound w\* on OPT.
2. **Lower energy.** It uses 12% to 26% less energy than the baselines on this benchmark. This is a trade-off against makespan.

---

## 6. Stress Testing

`run_stress_test.py` runs 5 suites. Each cell shows makespan and its ratio to a **proven lower bound on OPT (LB)**. LB is the larger of w\* and the bound from `theoretical_lower_bound`. A ratio is therefore an upper bound on the true ratio to OPT, and a value near 1.00 means nearly optimal.

Full data: [`output/stress_test_results.json`](output/stress_test_results.json)

> [!NOTE]
> Earlier versions of this document divided by w\* and called the result "× OPT", reporting heuristics at up to 3.31× OPT. That was wrong: w\* can be far below OPT. Those same runs are at most 1.99× LB.

### 6.1 Suite 1: Scaled LoRaWAN Density

| Configuration | n | LB | 2-Approx (Ours) | Greedy LL | Min-Min | Max-Min | Random |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 25 devices | 132 | 612 | 1,223 (2.00×) | 919 (1.50×) | 940 (1.54×) | 852 (1.39×) | 1,349 (2.20×) |
| 50 devices | 224 | 1,053 | 2,105 (2.00×) | 1,338 (1.27×) | 1,452 (1.38×) | 1,323 (1.26×) | 2,532 (2.40×) |
| 100 devices | 481 | 2,212 | 4,384 (1.98×) | 2,953 (1.33×) | 2,923 (1.32×) | 2,897 (1.31×) | 4,343 (1.96×) |
| 200 devices | 875 | 4,216 | 8,432 (2.00×) | 5,503 (1.30×) | 5,648 (1.34×) | 5,431 (1.29×) | 7,669 (1.82×) |
| 400 devices | 1,670 | 8,523 | 17,046 (2.00×) | 11,040 (1.29×) | 11,226 (1.32×) | 11,003 (1.29×) | 14,660 (1.72×) |

### 6.2 Suite 2: Graham (1966) List-Scheduling Instance (Identical Machines)

m(m - 1) unit jobs followed by 1 job of size m, so OPT = m. Greedy and Min-Min reach 2 - 1/m, as Graham's analysis predicts.

| Machines | n | LB | 2-Approx (Ours) | Greedy LL | Min-Min | Max-Min | Random |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| m = 4 | 13 | 4 | 8 (2.00×) | 7 (1.75×) | 7 (1.75×) | 4 (1.00×) | 7 (1.75×) |
| m = 8 | 57 | 8 | 16 (2.00×) | 15 (1.88×) | 15 (1.88×) | 8 (1.00×) | 15 (1.88×) |
| m = 16 | 241 | 16 | 32 (2.00×) | 31 (1.94×) | 31 (1.94×) | 16 (1.00×) | 34 (2.12×) |
| m = 32 | 993 | 32 | 64 (2.00×) | 63 (1.97×) | 63 (1.97×) | 32 (1.00×) | 58 (1.81×) |
| m = 48 | 2,257 | 48 | 96 (2.00×) | 95 (1.98×) | 95 (1.98×) | 48 (1.00×) | 93 (1.94×) |

### 6.3 Suite 3: Bottleneck Contention

Machine 0 is the only machine for several large jobs and is also fastest for many small ones. Large jobs alone force OPT ≥ LB here.

| Machines | n | LB | 2-Approx (Ours) | Greedy LL | Min-Min | Max-Min | Random |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| m = 4 | 48 | 300 | 320 (1.07×) | 435 (1.45×) | 435 (1.45×) | 300 (1.00×) | 440 (1.47×) |
| m = 6 | 104 | 600 | 600 (1.00×) | 835 (1.39×) | 835 (1.39×) | 600 (1.00×) | 880 (1.47×) |
| m = 8 | 215 | 1,000 | 1,000 (1.00×) | 1,395 (1.40×) | 1,395 (1.40×) | 1,000 (1.00×) | 1,595 (1.59×) |
| m = 12 | 446 | 1,500 | 1,500 (1.00×) | 2,080 (1.39×) | 2,080 (1.39×) | 1,500 (1.00×) | 2,680 (1.79×) |

### 6.4 Suite 4: Speed Skew

Machine 0 is 10–15× faster than the others. The weighted capacity bound gives LB.

| Machines | n | LB | 2-Approx (Ours) | Greedy LL | Min-Min | Max-Min | Random |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| m = 3 | 84 | 300 | 314 (1.05×) | 300 (1.00×) | 336 (1.12×) | 300 (1.00×) | 1,480 (4.93×) |
| m = 4 | 125 | 392 | 408 (1.04×) | 394 (1.00×) | 442 (1.13×) | 394 (1.00×) | 1,968 (5.02×) |
| m = 6 | 208 | 600 | 618 (1.03×) | 600 (1.00×) | 700 (1.17×) | 600 (1.00×) | 3,240 (5.40×) |

### 6.5 Suite 5: Unrelated Machine Contention

Each job runs on Machine 0 at cost 1 or on its own machine at cost 2, alongside jobs that only fit Machine 0.

| Machines | n | LB | 2-Approx (Ours) | Greedy LL | Min-Min | Max-Min | Random |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| m = 4 | 40 | 20 | 26 (1.30×) | 35 (1.75×) | 35 (1.75×) | 20 (1.00×) | 41 (2.05×) |
| m = 6 | 120 | 40 | 48 (1.20×) | 76 (1.90×) | 76 (1.90×) | 40 (1.00×) | 96 (2.40×) |
| m = 8 | 240 | 60 | 72 (1.20×) | 118 (1.97×) | 118 (1.97×) | 60 (1.00×) | 179 (2.98×) |
| m = 10 | 400 | 80 | 96 (1.20×) | 159 (1.99×) | 159 (1.99×) | 80 (1.00×) | 280 (3.50×) |

---

## 7. Cross-Suite Summary

Ratio to the proven lower bound, over all 21 instances:

| Algorithm | Lowest | Highest | Guarantee |
|---|:---:|:---:|:---:|
| **2-Approx (Ours)** | 1.00× | 2.00× | **≤ 2 × OPT** |
| Greedy Least-Loaded | 1.00× | 1.99× | None relied on here |
| Min-Min | 1.12× | 1.99× | None relied on here |
| Max-Min | 1.00× | 1.39× | None relied on here |
| Random Assignment | 1.47× | 5.40× | None |

Findings:

1. **Max-Min is the strongest performer on these instances.** It is at or near LB on the Suites 2–5 and below 1.40× on Suite 1.
2. **Greedy and Min-Min stay under 2× LB** on Suites 1–5, so these suites do not show them exceeding the 2 × OPT line.
3. **The 2-approximation always stays within its guarantee**, and it beats Greedy and Min-Min on Suites 3 and 5.
4. **Random assignment is the worst on most instances**, though the duty-cycle mask limits how bad it gets on Suite 1.

---

## 8. What These Results Mean for the BTP Thesis

- The 2-approximation does not win on average makespan. Report that directly.
- Its contribution is a proven bound on every instance, a certificate w\* ≤ OPT on every run, and a lower energy use on the LoRaWAN benchmark.
- These suites do not show a case where a heuristic exceeds 2 × OPT. To claim that heuristics can be worse than the guarantee, build an instance that proves it and measure it against a true lower bound.

---

## 9. References

1. **Graham, R.L.** "Bounds for certain multiprocessor anomalies", *Bell System Technical Journal* **45**, 1966, pp. 1563–1581. *(Greedy List Scheduling)*
2. **Ibarra, O.H. & Kim, C.E.** "Heuristic algorithms for scheduling independent tasks on nonidentical processors", *Journal of the ACM* **24(2)**, 1977, pp. 280–289. *(Min-Min, Max-Min)*
3. **Braun, T.D. et al.** "A comparison of eleven static heuristics for mapping a class of independent tasks onto heterogeneous distributed computing systems", *Journal of Parallel and Distributed Computing* **61(6)**, 2001, pp. 810–837. *(Comprehensive heuristic comparison)*
4. **Lenstra, J.K., Shmoys, D.B., Tardos, É.** "Approximation algorithms for scheduling unrelated parallel machines", *Mathematical Programming* **46**, 1990, pp. 259–271. *(2-approximation via LP rounding; 3/2 hardness lower bound)*
5. **Gairing, M., Monien, B., Woclaw, A.** "A faster combinatorial approximation algorithm for scheduling unrelated parallel machines", *Theoretical Computer Science* **380**, 2007, pp. 87–99. *(Our base algorithm)*

---

## 10. Implementation Files

| File | Description |
|---|---|
| [`baselines.py`](baselines.py) | All 4 baseline algorithm implementations |
| [`run_baseline_comparison.py`](run_baseline_comparison.py) | Single-instance comparison runner with ILP solver |
| [`run_stress_test.py`](run_stress_test.py) | Multi-input stress test |
| [`output/baseline_comparison.json`](output/baseline_comparison.json) | Single-instance results JSON |
| [`output/stress_test_results.json`](output/stress_test_results.json) | 5-suite stress test results JSON |
