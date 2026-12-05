# Proof of the 2-Approximation Upper Bound for the LoRaWAN Hypercycle Scheduler

**Project:** BTP — A Combinatorial Approximation Framework for Real-Time Packet Scheduling in LoRaWAN Networks

**Base Algorithm:** Gairing, Monien, Woclaw — *"A faster combinatorial approximation algorithm for scheduling unrelated parallel machines"*, Theoretical Computer Science 380 (2007), pp. 87–99.

---

## Table of Contents

1. [Problem Setting and Notation](#1-problem-setting-and-notation)
2. [Base Algorithm: Structural Overview](#2-base-algorithm-structural-overview)
3. [Proof of the Inner Loop (Unsplittable-Blocking-Flow)](#3-proof-of-the-inner-loop-unsplittable-blocking-flow)
4. [Proof of the Outer Loop (Unsplittable-Truemper)](#4-proof-of-the-outer-loop-unsplittable-truemper)
5. [Central Theorem: OPT(P) ≥ w + 1 Lower Bound Certificate](#5-central-theorem-optp--w--1-lower-bound-certificate)
6. [Proof of the 2-Approximation Guarantee (Theorem 3.4)](#6-proof-of-the-2-approximation-guarantee-theorem-34)
7. [Extension to the LoRaWAN Hypercycle Scheduler](#7-extension-to-the-lorawan-hypercycle-scheduler)
8. [Complete Running Time Analysis](#8-complete-running-time-analysis)
9. [Summary of All Guarantees](#9-summary-of-all-guarantees)
10. [Pre-scheduling lower bound](#10-a-proven-lower-bound-on-opt)
11. [Constructive frame admission](#11-constructive-frame-admission)
12. [Exact benchmark optimum](#12-exact-benchmark-optimum)

---

## 1. Problem Setting and Notation

### 1.1 Unrelated Parallel Machine Scheduling (R || C_max)

We schedule a set J = {J_0, J_1, ..., J_{n-1}} of n independent jobs on a set M = {M_0, M_1, ..., M_{m-1}} of m unrelated parallel machines. In our LoRaWAN context:

- **Jobs** = real-time LoRa packets
- **Machines** = logical (SF, Channel) pairs; m = N_ch × N_sf = 48
- **Processing time** p_ij = Time-on-Air (ToA) of packet J_i on machine M_j (integer ms, or INF if infeasible)

### 1.2 Key Definitions

| Symbol | Definition |
|---|---|
| α : J → M | Assignment of jobs to machines |
| δ_j(P, α) = ∑_{i: α(i)=j} p_ij | Load on machine j under assignment α |
| Cost(P, α) = max_j δ_j(P, α) | Makespan of assignment α |
| OPT(P) = min_α Cost(P, α) | Optimal makespan |
| U = max_{p_ij < INF} p_ij | Maximum finite processing time |
| A = \|{(i,j) : p_ij < INF}\| | Number of feasible (job, machine) pairs |
| w | Candidate makespan parameter |
| b = 1 + 1/m | Gain rounding base |
| c_ij = floor(log_b(p_ij)) | Edge cost (Truemper transformation) |
| γ_ij = b^(c_ij) | Rounded gain factor |
| π : V → R | Node potential function |

### 1.3 Machine Partitioning

Given a w-feasible assignment α (meaning p_{i, α(i)} ≤ w for all i), we partition the machines:

```
M^-(α) = {j : δ_j(P, α) ≤ w}          (Underloaded / Sinks)
M^0(α) = {j : w + 1 ≤ δ_j(P, α) ≤ 2w}  (Medium / Transit)
M^+(α) = {j : δ_j(P, α) ≥ 2w + 1}      (Overloaded / Sources)
```

> [!IMPORTANT]
> If M^+(α) = ∅, then Cost(P, α) ≤ 2w. This is the target condition for a successful 2-approximation.

### 1.4 Residual Network

The directed bipartite residual graph G_α(w) = (V, E_α(w)) has node set V = J ∪ M and:

- **Backward edges** E_α^1 = {(j, i) : α(i) = j, p_ij ≤ w} — represent "unassigning" job i from machine j
- **Forward edges** E_α^2 = {(i, j) : α(i) ≠ j, p_ij ≤ w} — represent "reassigning" job i to machine j

### 1.5 Gain Rounding and Reduced Costs

Edge costs under Truemper's logarithmic transformation:

```
c_ij = floor(log_b(p_ij)),    γ_ij = b^(c_ij)
```

The key property of rounding:

```
γ_ij ≤ p_ij ≤ b · γ_ij    for all (i, j)
```

Reduced costs with node potentials π:

```
c_uv^π = c_uv - π(u) + π(v) ≥ 0    for all (u, v) in E_α(w)
```

This is the **reduced cost optimality condition** maintained throughout the algorithm.

---

## 2. Base Algorithm: Structural Overview

The complete 2-approximation framework has three nested layers:

```mermaid
graph TD
    A["Binary Search over w"] --> B["Unsplittable-Truemper(α, P, C, w)<br/>Outer loop: O(m log m) iterations"]
    B --> C["Unsplittable-Blocking-Flow(α, G'α, P, w)<br/>Inner loop: O(m) phases"]
    C --> D["Helpful Path Construction<br/>Push jobs along admissible paths"]
```

1. **Binary Search** (Theorem 3.4): Finds the critical w* such that OPT(P) ≥ w* and an assignment with all loads ≤ 2w* exists.
2. **Unsplittable-Truemper** (Theorem 3.3): For a fixed w, either finds an assignment with M^+ = ∅ (all loads ≤ 2w), or certifies OPT(P) ≥ w + 1.
3. **Unsplittable-Blocking-Flow** (Theorem 2.3): Pushes jobs from M^+ to M^- along helpful paths until no augmenting path exists.

---

## 3. Proof of the Inner Loop (Unsplittable-Blocking-Flow)

### 3.1 Helpful Machines and Helpful Paths

> **Definition (Helpful Machine).** A machine j with a live admissible successor is *helpful* if h(j) < INF and δ_j(α) ≥ w + 1 + p_{s(j), j}, where s(j) is the first admissible successor of j and h(j) is its height (hop-distance to M^-).

> **Definition (Helpful Path).** A helpful path v_0, v_1, ..., v_r alternates between machines (v_{2i} in M) and jobs (v_{2i+1} in J) such that:
> 1. v_0 is a helpful machine of minimum height
> 2. Every edge (v_i, v_{i+1}) is admissible: h(v_i) = h(v_{i+1}) + 1
> 3. Intermediate machines stay in M^0: w + 1 ≤ δ_{v_{2i}} + p_in - p_out ≤ 2w
> 4. Terminal machine v_r stays below 2w: δ_{v_r} + p_received ≤ 2w

### 3.2 Load Invariance Lemma (Lemma 2.2)

**Lemma (Load Invariance).** Let β be the assignment computed by Unsplittable-Blocking-Flow. Then:

1. j in M^-(α) => δ_j(P, β) ≥ δ_j(P, α) *(sink loads never decrease)*
2. j in M^0(α) => w + 1 ≤ δ_j(P, β) ≤ 2w *(medium machines stay medium)*
3. j in M^+(α) => δ_j(P, β) ≤ δ_j(P, α) *(source loads never increase)*

**Proof.**

For a single push, the first machine loses one job and retains load at least $w+1$. An interior machine ends in $[w+1,2w]$, and the terminal machine gains one job without exceeding $2w$. A machine initially at most $w$ can only receive until it enters the middle band. Once in the middle band a machine stays there. A machine initially above $2w$ can only give until it enters that band. This proves all three inequalities across successive pushes.

> **Implementation note.** The Python blocking-flow routine considers every helpful machine that can still reach a sink in the fixed level graph, including moderately loaded machines. It builds successor/predecessor sets once per BFS phase and deletes unusable edges after each push. It stops when no overloaded machine can reach a sink. The paper's optimized running time assumes incremental edge lists.

### 3.3 Blocking Property (Theorem 2.3)

**Theorem.** Algorithm Unsplittable-Blocking-Flow(α, G'_α(w), P, w) takes time O(m · A) and computes an assignment β such that **there is no path from M^+(β) to M^-(β) in G'_β(w)**.

**Proof.**

The algorithm works in phases. In each phase:

1. **Height computation:** BFS computes h(v) = dist(v, M^-) in the admissible graph. Cost: O(A).
2. **Pushing loop:** Within a phase, helpful paths are found and jobs are pushed along them. Each push reassigns at least one job and reverses at least two edges. The newly reversed edges have heights that increase by 1 relative to their predecessors, making them non-admissible with respect to the current height function.
3. **Phase termination:** A phase ends when no more admissible paths from M^+ (at the current minimum height d) reach M^-. This happens because each push eliminates at least one admissible edge, and pushed edges become non-admissible.
4. **Phase count:** After each phase, the minimum height d = min_{j in M^+} h(j) strictly increases. Since heights are bounded by the diameter of the bipartite graph (which is at most 2m), there are at most m phases.
5. **Total work per phase:** BFS traverses the admissible graph in O(A). The helpful path constructions and job pushes within one phase visit each edge at most once (edges are deleted once saturated). Total work per phase: O(A).
6. **Total running time:** m phases × O(A) per phase = O(m · A).

**Upon termination**, there is no path from M^+(β) to M^-(β) in the admissible graph G'_β(w). This blocking property is the key output consumed by the outer loop.

---

## 4. Proof of the Outer Loop (Unsplittable-Truemper)

### 4.1 Path Gain Invariant (Lemma 3.1)

**Lemma 3.1 (Path Gain Lower Bound).** Unsplittable-Truemper maintains the invariant: for each path W in G_α(w) from any machine in M^+ to any other machine in M, the cumulative rounded gain satisfies:

```
γ(W) = ∏_{(i,j) in W} γ_ij ≥ 1
```

**Proof.**

We prove this is an invariant of the algorithm by induction on the iterations.

**Base case:** Initially, each job i is assigned to j = argmin_k p_ik, meaning p_{i, α(i)} ≤ p_ij for all j. Consider any path W from machine u in M^+ to some machine v. The path alternates: u → i_1 → u_1 → i_2 → u_2 ...

For each job i_k on the path, the backward edge from the current assignment has gain γ_{i_k, α(i_k)}^(-1) (the reciprocal) and the forward edge to the next machine has gain γ_{i_k, u_k}. The product for each job's two edges is:

```
γ_{i_k, u_k} / γ_{i_k, α(i_k)} = b^floor(log_b(p_{i_k, u_k})) / b^floor(log_b(p_{i_k, α(i_k)}))
```

Since α(i_k) was chosen as the machine with minimum p_{i_k, j} among those with p ≤ w, we have p_{i_k, α(i_k)} ≤ p_{i_k, u_k}, which gives c_{i_k, α(i_k)} ≤ c_{i_k, u_k}. Therefore γ(W) ≥ 1 initially. (Base case holds)

**Inductive step:** Assume the claim holds before a reassignment. The algorithm only reassigns jobs along shortest paths from M^+_min (the set of M^+ machines with minimum potential) to M^-.

Let job i be reassigned from machine u to machine v, where j in M^+_min. Define:
- x = γ(W_{j, u}) — minimum-gain path from j to u
- y = γ(W_{u, v}) — minimum-gain path from u to v

Then γ(W_{j, v}) = x · y.

For any machine k in M^+ and any other machine h, consider path W_{k, h}:

- **If W_{k, h} does not pass through (v, i, u):** Then γ(W_{k, h}) is unchanged, and γ(W_{k, h}) ≥ 1 by the inductive hypothesis.
- **If W_{k, h} uses the new reverse edge (v, i, u):** The new gain of this two-hop detour is γ(W_{v, u}) = 1/y (reciprocal of the path from u to v). Then:

```
γ(W_{k, h}) = γ(W_{k, v}) · γ(W_{v, u}) · γ(W_{u, h}) = γ(W_{k, v}) · (1 / y) · γ(W_{u, h})
```

Since j has minimum potential among M^+: γ(W_{k, v}) ≥ x · y

Therefore:
```
γ(W_{k, h}) ≥ (x · y) · (1 / y) · γ(W_{u, h}) = x · γ(W_{u, h})
```

Since j has a path to u with gain x, and by the inductive hypothesis γ(W_{j, h}) ≥ 1, we know γ(W_{u, h}) ≥ 1/x.

Thus:
```
γ(W_{k, h}) ≥ x · (1 / x) = 1
```

> [!NOTE]
> **Why M^+_min is critical:** This proof relies crucially on restricting reassignments to shortest paths from M^+_min (machines in M^+ with minimum potential π). Without this restriction, the key inequality γ(W_{k, v}) ≥ x · y would fail, and the invariant could not be maintained. This is the main algorithmic insight of Gairing et al.

### 4.2 Iteration Count of the Outer Loop

**Claim:** Unsplittable-Truemper executes at most O(m · log m) iterations of the while loop.

**Proof.**

In each iteration:
1. The potential π(u) for each u in M^+ **never decreases** (potentials are updated as π ← π + d, where d ≥ 0).
2. After Unsplittable-Blocking-Flow, either M^+_min = ∅ (meaning all sources were emptied or moved to higher potentials), or the shortest-path distance from any u in M^+_min to M^- is at least 1 (because the blocking flow saturated all zero-distance paths).
3. In either case, π(u) for u in M^+_min increases by at least 1 in the next iteration.
4. The algorithm terminates when there exists u in M^+ with π(u) ≥ log_b(m).

Since:
```
log_b(m) = log_2(m) / log_2(1 + 1/m) = O(m · log m)
```
and all edge costs and potential increments are non-negative integers, the minimum potential among M^+ increases by at least 1 in each iteration. Therefore at most O(m · log m) iterations are possible.

---

## 5. Central Theorem: OPT(P) ≥ w + 1 Lower Bound Certificate

### 5.1 Flow Decomposition Lemma (Lemma 2.1)

**Lemma (Decomposition Theorem).** Let f and g be two feasible generalized flows in G = (J ∪ M, E). Then g equals f plus fractional flow on:

(a) directed cycles in G_f, and  
(b) directed paths in G_f with endpoints in M, where no endpoint of one path is the start of another.

**Proof.** Define h = g - f and E_tilde = {(i, j) : h_ij > 0, (i, j) in E_f} ∪ {(j, i) : h_ij < 0, (i, j) in E_f}. We verify E_tilde ⊆ E_f:

- g_ij > f_ij => f_ij < u(i, j) => (i, j) in E_f
- g_ij < f_ij => f_ij > 0 => (j, i) in E_f

Since both f and g send all supply from job nodes J, flow conservation holds at all job nodes in E_tilde. The standard flow decomposition argument then applies: decompose into cycles first (each removing at least one edge), then into paths (each removing at least one edge). Since job nodes satisfy conservation, all path endpoints must be machine nodes.

### 5.2 Key Lower Bound Lemma (Lemma 3.2)

**Lemma 3.2.** Let (G, Γ) be a generalized maximum unsplittable flow problem. Let f be a feasible unsplittable flow with:
- δ_u(Γ, f) ≥ s for all u in M
- δ_{u_hat}(Γ, f) ≥ s + t for some u_hat in M
- γ(K) ≥ 1 for each cycle K in G_f
- γ(W) ≥ 1 for each path W from u_hat to any other machine

Then OPT(Γ) ≥ s + t/m.

**Proof.**

Let f* be an optimum fractional flow in (G, Γ). Define f_tilde = f* - f.

Apply the cycle/path decomposition (Lemma 2.1):

1. **Cycles:** Since γ(K) ≥ 1 for all cycles K, pushing flow along any cycle does not decrease the load on any machine.
2. **Paths:** By the decomposition, no end node of a path is a starting node of another path. Since δ_{u_hat} ≥ s + t and f* achieves makespan OPT(Γ), the flow f_tilde must reduce u_hat's load by at least s + t - OPT(Γ) units.
3. **Gain preservation on paths from u_hat:** Since γ(W) ≥ 1 on every path from u_hat to any other machine, the total flow received by the destination machines is **at least as large** as the flow sent from u_hat.
4. **Load distribution:** The total load redistributed from u_hat arrives at other machines with a gain factor ≥ 1. Since there are at most m - 1 other machines, and the total excess at u_hat above s is t, at least one machine must receive load ≥ t/m.
5. **Combined bound:** Every machine already had load ≥ s, so at least one machine has final load ≥ s + t/m:

```
OPT(Γ) ≥ s + t / m
```

### 5.3 Main Theorem (Theorem 3.3): Lower Bound Certificate

**Theorem 3.3.** Algorithm Unsplittable-Truemper takes time O(m² · A · log m). Furthermore, if it terminates with M^+ ≠ ∅, then OPT(P) ≥ w + 1.

**Proof.**

*Running time:* Established in §4.2 — at most O(m · log m) outer iterations, each costing O(m · A) for the inner blocking flow. Total: O(m² · A · log m).

*Lower bound:* Let β be the final assignment. Since the graph G_α(w) only contains edges for processing times ≤ w, no job is ever assigned to a machine with p_ij ≥ w + 1. If the optimum assigns some job i to a machine j with p_ij ≥ w + 1, then immediately OPT(P) ≥ w + 1. So assume the optimum also only uses edges with p_ij ≤ w.

The algorithm maintains the reduced cost optimality condition for rounded gains Γ. Since γ_ij ≤ p_ij ≤ b · γ_ij:

```
δ_u(P, β) ≤ b · δ_u(Γ, β)    for all u in M
```

Termination occurs in one of two cases:

---

**Case I: No path from M^+ to M^- in G_β(w).**

Define M_tilde as the set of machines reachable from M^+ in G_β(w). The jobs assigned to machines in M_tilde cannot be redistributed to machines outside M_tilde.

For each j in M_tilde: δ_j(P, β) ≥ w + 1, hence δ_j(Γ, β) ≥ (1/b) · (w + 1).

Since M^+ ≠ ∅, there exists v in M_tilde with δ_v(P, β) ≥ 2w + 1, hence δ_v(Γ, β) ≥ (1/b) · (2w + 1).

The reduced cost optimality ensures γ(K) ≥ 1 for all cycles K. By Lemma 3.1, γ(W) ≥ 1 for all paths from any M^+ machine to any other machine.

Applying Lemma 3.2 with s = (1/b) · (w + 1) and t = (1/b) · w:

```
OPT(Γ) ≥ (1/b) · (w + 1 + w/m)
```

Since b = 1 + 1/m:

```
(1/b) · (w + 1 + w/m) = (m / (m + 1)) · (((m + 1)w + m) / m) = ((m + 1)w + m) / (m + 1) = w + m / (m + 1) > w
```

Therefore:

```
OPT(P) ≥ OPT(Γ) > w
```

Since OPT(P) is an integer: **OPT(P) ≥ w + 1**

---

**Case II: There exists u in M^+ with π(u) ≥ log_b(m).**

The reduced cost optimality gives: for any path W from u to any sink v in M^-:

```
c^π(W) = c(W) - π(u) + π(v) ≥ 0
```

Since π(v) = 0 for v in M^-:

```
c(W) ≥ π(u) ≥ log_b(m)
```

Therefore:

```
γ(W) = b^(c(W)) ≥ b^(log_b(m)) = m
```

For an integral solution of makespan at most w, every assigned job uses an edge with duration at most w. On this restricted graph the generalized-flow decomposition argument of Gairing, Monien and Woclaw, Theorem 3.3, excludes such a solution at the potential ceiling. We invoke the published proof for the transported rounded flow. Its comparison concerns flow sent along decomposition paths. Independently rounding and subtracting two machine loads does not establish the needed inequality.

This certificate applies to integral assignments. At w = 1, three identical rows (1,2,2,2,2) have integral optimum 2. An unrestricted fractional assignment can leave one job on machine 0 and split each remaining job between two unused machines, giving load 1 everywhere. [Published proof](https://www.sciencedirect.com/science/article/pii/S0304397507001594)

---

## 6. Proof of the 2-Approximation Guarantee (Theorem 3.4)

**Theorem 3.4 (2-Approximation).** The algorithm computes an assignment α with:

```
Cost(P, α) ≤ 2 · OPT(P)
```

in time O(m² · A · log m · log(n · U)).

**Proof.**

We perform binary search over w in [w_min, w_max], where:

```
w_min = max( max_{i in J} min_{j in M} p_ij, ceil(sum_i min_j p_ij / m) )
w_max = sum_i min_j p_ij
```

w_max is a valid upper bound on OPT, because all jobs on their fastest machines have load at most this sum. Both bounds on OPT are immediate, so if w* = w_min the first call below is not needed.

We locate the critical threshold w* such that:
- Unsplittable-Truemper(α, P, C, w* - 1) returns with M^+ ≠ ∅
- Unsplittable-Truemper(α, P, C, w*) returns with M^+ = ∅

**From the first call** (Theorem 3.3): OPT(P) ≥ (w* - 1) + 1 = w*.

**From the second call:** M^+ = ∅ means every machine j satisfies δ_j(P, α) ≤ 2w*.

Therefore:

```
Cost(P, α) = max_j δ_j(P, α) ≤ 2w* ≤ 2 · OPT(P)
```

Regression checks compare small assignments with exhaustive enumeration.

**Running time:** Each call to Unsplittable-Truemper costs O(m² · A · log m). The binary search executes O(log(w_max - w_min)) = O(log(n · U)) iterations. Total:

```
O(m² · A · log m · log(n · U))
```

---

## 7. Extension to the LoRaWAN Hypercycle Scheduler

### 7.1 Your Algorithm's Three-Phase Structure

Your LoRaWAN Hypercycle Scheduler (Algorithm 3) extends the base 2-approximation with LoRaWAN-specific constraints:

| Phase | Function | Guarantee |
|---|---|---|
| **Phase 1** | Binary search + Unsplittable-Truemper | C_max_mach(α) ≤ 2 · OPT(P) |
| **Phase 2** | Per-machine EDF timeline + segment tree demod tracking + deadline-aware repair | Non-preemption + Ω(t) ≤ 8, load ≤ 2w* |
| **Phase 3** | Priority-based packet dropping | Terminates, keeps load ≤ 2w* |

### 7.2 What Dropping Preserves

Let J_P1 be the packets of the last Phase 1 run, with threshold w*.

**Claim.** The final assignment satisfies C_max_mach(α_final) ≤ 2w* ≤ 2 · OPT(J_P1, P).

**Proof.** Phase 1 gives δ_j ≤ 2w*. Phase 1.5 and the Phase 2 repair only accept a move if the target load stays ≤ min(2w*, H). A move lowers the source load. Dropping a packet only lowers a load. So every load stays ≤ 2w*, and w* ≤ OPT(J_P1, P) by Theorem 3.3. ∎

> [!WARNING]
> The bound does **not** hold against OPT of the scheduled subset alone. Dropping packets can lower OPT below w*. Example: m = 10, ten jobs of length 100 on any machine, and ten light jobs of length 20 all assigned to one machine. Load is 200 ≤ 2w*. After dropping the ten heavy jobs, OPT of the rest is 20 and the ratio is 10.

### 7.3 Timeline Makespan vs. Machine Load Makespan

> [!WARNING]
> The 2-approximation guarantee applies to the **machine load makespan** C_max_mach = max_j δ_j, not to the **timeline span** C_max_time = max_i f_i.

The timeline span accounts for:
- Release time offsets r_i
- Non-preemptive serialization gaps
- Demodulation-aware time-shifting

For the scheduled packets, the relationship is:

```
C_max_mach(α) ≤ C_max_time ≤ H
```

The machine load makespan lower-bounds the timeline span (you cannot do better than the total work on the busiest machine), and the timeline span is clamped to the hypercycle H.

### 7.4 Formal Upper Bound Statement for the Complete Framework

**Theorem (Main Result — Upper Bound of the LoRaWAN Hypercycle Scheduler).**

Let J be the input packet set, M the set of m = N_ch × N_sf machines, P the ToA matrix, H the hypercycle duration, and N_demod_max = 8 the gateway demodulation limit.

The LoRaWAN Hypercycle Scheduler produces a schedule S and a dropped set J_drop such that:

1. **2-Approximation on Machine Load:**
   ```
   C_max_mach(α) ≤ 2w* ≤ 2 · OPT(J_P1, P)    where J_P1 = packets of the last Phase 1 run
   ```
2. **Feasibility Invariants:** For all scheduled packets in S:
   - **Non-preemption:** No two transmissions overlap on the same (SF, Channel) pair
   - **Release and deadline:** r_i ≤ s_i and f_i ≤ D_i for all i in J_sched
   - **Demod constraint:** Ω(t) ≤ 8 for all t in [0, H]
3. **Drop rule:** The dropped packet is the lowest by (priority, -deadline, id) among the offenders and the scheduled packets that block them. This is a heuristic. It does not guarantee that the set of scheduled packets is maximal, or that every kept packet has higher priority than every dropped one.

---

## 8. Complete Running Time Analysis

### 8.1 Per-Component Breakdown

| Component | Conservative Python work |
|---|---|
| Matrix scan | $O(nm)$ |
| Blocking flow | With $S=n+m+A$, at most $m$ level graphs and $A$ edge-consuming pushes per graph. Scanning sources, sorting live successors and reversing residual edges costs at most $O(m S^2 \log(2+S))$ overall. |
| Phase 1 | Multiply blocking work plus the matrix scans and shortest-path search by $O(m\log(2+m))$ iterations and $O(\log(2+\sum_i a_i))$ threshold probes. |
| EDF placement | Let $D$ count heap dispatches, including receiver waits and stale cursors after relocation. Each dispatch scans at most $n$ pending jobs, tests at most $m$ machines with at most $H+1$ segment-tree queries per machine, and can check at most $n$ prior intervals for blockers. A conservative bound per pass is $O(H+nm+D(n\log(2+H)+m(H+1)\log(2+H)+\log(2+m)))$. Between consecutive final placements or rejections each redispatch advances its machine event by at least one integer slot, so $D\le n+(n+1)m(H+1)$. A failed pass removes one packet. |
| Constructive admission | For $q$ candidates, $O(q\log(2+q)+qm)$ per trial. A frame can test every growing prefix and invoke full packing on each failure. |

These operation counts use unit-cost arithmetic. The faster complexity statements in Sections 3–6 describe the paper's edge-list implementation.

## 9. Summary of All Guarantees

### Approximation Quality

| Property | Guarantee | Source |
|---|---|---|
| Machine load makespan | C_max_mach ≤ 2 · OPT(J_P1) | Theorem 3.4 (Gairing et al.), §7.2 |
| Lower bound certificate | If Truemper fails → OPT ≥ w + 1 | Theorem 3.3 |
| Approximation factor | **2**. No polynomial algorithm beats 3/2 unless P = NP (Lenstra et al.), and the gap is open | Binary search + Theorem 3.3 + 3.4 |
| Dropping | Load stays ≤ 2w*, not ≤ 2 · OPT of the scheduled subset | §7.2 |

### Feasibility

| Constraint | Enforcement Mechanism |
|---|---|
| Non-preemption per (SF, CH) | EDF per-machine cursor |
| Release and deadline | Phase 2 placement check |
| Demod limit Ω(t) ≤ 8 | Segment tree range-max query |
| Hypercycle C_max_time ≤ H | Phase 2 placement check (finish ≤ min(D_i, H)) |

### Key Proof Chain

```
Lemma 2.2 (Load Invariance)
  └── Theorem 2.3 (Blocking Property of Inner Loop, O(m · A))
        └── Lemma 3.1 (Path Gain Invariant γ(W) ≥ 1)
              └── Lemma 3.2 (Lower Bound from Flow Decomposition)
                    └── Theorem 3.3 (OPT ≥ w + 1 Certificate, O(m² · A · log m))
                          └── Theorem 3.4 (2-Approximation via Binary Search)
                                └── LoRaWAN Extension (§7: load ≤ 2w* survives Phases 1.5, 2, 3)
```

---

## 10. A Proven Lower Bound on OPT

An earlier version of this document claimed a closed-form upper bound X_tight = 2(⌈W/m⌉ + p_max) with C_max ≤ 2 · OPT ≤ X_tight. That claim was false and has been removed: on the original benchmark X_tight = 804 ms while the load was 1,545 ms, and its proof inferred an upper bound on w* with no argument. It also ignored deadlines and the demod limit. A related claim about rounding an LP with an energy constraint has been removed too, because no code used it and its proof did not hold.

What the code computes instead is a lower bound (`theoretical_lower_bound`).

**Theorem.** Let a_i = min_j p_ij, let r_j = max_i a_i / p_ij over finite entries, and let F_j be the total time of jobs whose only usable machine is j. Then:

```
OPT ≥ max( max_i a_i,  max_j F_j,  ceil( sum_i a_i / sum_j r_j ) )
```

**Proof.** The first two terms are immediate. Let x be a fractional assignment with loads ≤ L. Since a_i ≤ r_j · p_ij for every usable pair:

```
sum_i a_i = sum_ij x_ij a_i ≤ sum_j r_j sum_i x_ij p_ij ≤ L · sum_j r_j
```

OPT is an integer, so the ceiling is valid. ∎

Since r_j ≤ 1, the third term is at least ⌈W/m⌉.

**How to use it.** If the bound exceeds H, some packet must be dropped. If it does not, nothing is proven. For example, 100 packets at t = 0 with 100 ms deadlines have a low bound, yet the scheduler drops most of them.

For any eligible machine set $S$, group the jobs whose finite entries occur exactly on $S$. Their total minimum airtime must be processed on those machines. Dividing that work by $|S|$ and rounding up gives another lower bound. Taking the maximum across groups includes the singleton forced-load term. On the default matrix this raises the pre-scheduling bound to 1,237 ms.

## 11. Constructive frame admission

For each trial set let $a_i=\min_j p_{ij}$ and $L=\max(\max_i a_i,\lceil\sum_i a_i/m\rceil)$. Every assignment spends at least $a_i$ on packet $i$, so $L\leq\mathrm{OPT}$ for the machine-load objective.

The fast path processes packets in deadline order. It chooses a finite machine option with duration at most $L$ and resulting load at most $2L$. The start is the latest of release, machine availability and earliest receiver availability. The finish must fit both the packet deadline and the frame. With energy enabled, the first preference among eligible placements is lower modeled energy. The scheduler keeps the complete placement as the admission witness.

Inductively each appended interval respects its time window and starts after the previous use of both resources. Each receiver lane serves one packet at a time, so occupancy stays within the configured limit. The load check gives $C_{\max}^{\mathrm{mach}}\leq 2L\leq 2\mathrm{OPT}$ on this trial set. When construction fails, the scheduler tries the full packing algorithm and retains the previous successful schedule if the new candidate is deferred or dropped.

Three packets of 4 ms restricted to one of three machines illustrate the error in the former rule. With release zero, deadline and frame length 10 ms, and three receivers, $L=4$ ms. The former test accepted because $2L=8$ ms, although the only usable machine needs 12 ms. Gairing et al., Theorem 3.4, bounds assignment load against the optimum. It supplies no deadline admission test.


## 12. Exact benchmark optimum

For the default 50-device, 224-packet matrix, the optimum machine-load makespan is **1,238 ms**. This certificate concerns the assignment before release times, deadlines and receiver placement.

**Lower bound.** The packets restricted to the eight SF7 machines consist of 60, 20, 20 and 25 packets with airtimes 62, 72, 88 and 119 ms. They need 9,895 ms in total. A capacity of 1,237 ms per channel leaves one millisecond unused across all eight. The restricted packets alone must therefore form seven loads of exactly 1,237 ms and one of 1,236 ms. Enumerate nonnegative integer solutions of $62a+72b+88c+119d=t$ by ranging each count from zero to the integer quotient of $t$ by its weight. The maximum $a$ is 5 at $t=1237$ and 10 at $t=1236$. Such channels accommodate at most 45 of the required 60 packets of size 62. Hence every assignment needs at least 1,238 ms.

**Matching assignment.** Use the highest eligible SF for each packet. Each vector below lists the counts of its airtimes on one channel. Repeated patterns occupy separate channels.

| SF | Airtimes in vector order (ms) | Eight channel patterns |
|---|---|---|
| 7 | 62, 72, 88, 119 | (0,0,10,3), (0,2,7,4), three copies of (7,0,1,6), three copies of (13,6,0,0) |
| 8 | 165, 134, 114 | (5,1,2), two copies of (3,4,1), (2,4,3), four copies of (3,3,2) |

For each higher SF, sort its packets by descending airtime and assign each to its least-loaded channel. The peak loads for SF9 through SF12 are respectively 576, 1195, 988 and 0 ms. The maximum across all machines is 1,238 ms. The regression test reconstructs the matrix, enumerates both counting bounds and assigns all 224 packet IDs. Reproduce it with `python -m pytest -q -k exact_machine_load_certificate`.

The monolithic scheduler produced a 2,145 ms load, an observed ratio of **1.733** to this exact optimum. The certificate exploits this particular instance's repeated airtimes and machine eligibility. The general approximation proof is independent of it.
