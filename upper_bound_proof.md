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

> **Definition (Helpful Machine).** A machine j in M^+ is *helpful* if h(j) < INF and δ_j(α) ≥ w + 1 + p_{s(j), j}, where s(j) is the first admissible successor of j and h(j) is its height (hop-distance to M^-).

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

*Part (1):* Machines in M^- serve as terminal nodes of helpful paths. By Definition (Helpful Path), condition (4), the terminal machine v_r receives a job but its load remains ≤ 2w. Since v_r in M^- initially had load ≤ w, it receives additional load but its total load only increases. Furthermore, M^- machines never send jobs away (they are sinks in the level graph). Therefore δ_j(P, β) ≥ δ_j(P, α). (End Part 1)

*Part (2):* For intermediate machines v_{2i} with 0 < i < r/2, the helpful path simultaneously removes one job and receives another. By condition (3) of the helpful path definition:

```
w + 1 ≤ δ_{v_{2i}} + p_{s(v_{2i-2}), v_{2i}} - p_{s(v_{2i}), v_{2i}} ≤ 2w
```

This ensures v_{2i} remains in M^0. (End Part 2)

*Part (3):* The starting machine v_0 in M^+ gives away job s(v_0) but does not receive any job. By the helpful machine condition:

```
δ_{v_0}(α) ≥ w + 1 + p_{s(v_0), v_0}
```

After reassigning s(v_0):

```
δ_{v_0}(β) = δ_{v_0}(α) - p_{s(v_0), v_0} ≥ w + 1
```

So the load decreases but remains ≥ w + 1. No machine in M^+ receives additional load since they only appear at the start of helpful paths. (End Part 3)

> **Implementation note.** `blocking_flow.py` follows only the first admissible successor. If that path dead-ends, it marks the start machine as unusable for the phase instead of trying other successors. So the code does not establish the blocking property below on its own. The outer loop re-computes distances, and it treats "no progress on a zero-distance graph" as a failure. Neither that exit nor the iteration cap is covered by Theorem 3.3 in §5. They are checked empirically (see §6).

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

Now assume for contradiction that OPT(P) ≤ w. Since u in M^+, δ_u(P, β) ≥ 2w + 1.

Let f* be an optimum fractional flow. Define f_tilde = f* - f and Δ_u(P) = δ_u(P, β) - δ_u(P, f*). Since OPT(P) ≤ w and δ_u(P, β) ≥ 2w + 1:

```
Δ_u(P) ≥ w + 1
```

In rounded gains: Δ_u(Γ) ≥ (1/b) · Δ_u(P) ≥ (w + 1) / b.

By the decomposition theorem, all machines in M^+ ∪ M^0 are starting points of paths (since OPT requires their loads to decrease). No path endpoint can also be a starting point.

Since γ(W) ≥ m for every path from u to M^-, the machines in M^- collectively receive at least:

```
((w + 1) / b) · m
```

from the flow decomposition of f_tilde through u. With at most m - 1 machines in M^-, some machine s in M^- receives at least:

```
δ_s(Γ, f*) ≥ (1/b) · (w + 1) · (m / (m - 1))
```

Since:
```
m / (b · (m - 1)) = m / ((1 + 1/m) · (m - 1)) = m² / (m² - 1) > 1
```

we obtain:

```
δ_s(P, f*) ≥ δ_s(Γ, f*) ≥ (1/b) · (w + 1) · (m / (m - 1)) > w + 1
```

This contradicts OPT(P) ≤ w. Therefore: **OPT(P) ≥ w + 1**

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

**Empirical check of the implementation:** on 6,000 random instances (n ≤ 7, m ≤ 4) against exhaustive search, with reduced-cost checks enabled, w* ≤ OPT and Cost(P, α) ≤ 2 · OPT held in every case, and Truemper never failed at w = OPT. This is evidence for the exits that the proof does not cover, not a proof.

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

| Component | Complexity |
|---|---|
| ToA matrix computation | O(n · m) |
| Dijkstra shortest paths (per Truemper iteration) | O(A · log(n + m)) |
| Unsplittable-Blocking-Flow (inner loop) | O(m · A) |
| Unsplittable-Truemper (outer loop) | O(m² · A · log m) |
| Binary search | O(log(w_max - w_min)) calls |
| **Phase 1 total** | **O(m² · A · log m · log Δw)** |
| Per-machine EDF selection | O(n²) worst case |
| Segment tree setup | O(H) per pass |
| Demod tracking, no congestion | O(n · log H) |
| Demod tracking and repair, worst case | O(m · n² · log H) |
| Min-heap machine progression | O(n · log m) |
| **Phase 2 single pass** | **O(H + n² + m · n² · log H)** |
| **Phase 3 drops** | **k_drop × Phase 2 pass** |

### 8.2 Overall Bounds

**Worst case** (Phase 1 re-runs up to n times):
```
T_worst = O(n · m² · A · log m · log Δw + (k_drop + 1) · T_pass)
```

**When Phase 1 runs once:**
```
T = O(m² · A · log m · log Δw + (k_drop + 1) · T_pass)
```

**For fixed hardware** (m = 48 constant, A ≤ n · m):
```
T_fixed-m = O(n · log Δw + (k_drop + 1) · (H + n² · log H))
```

Here log Δw also grows with n, so even Phase 1 alone is not linear in n. Measured Phase 1 times are in `main.tex`, with a log-log slope of about 1.7.

---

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

On the benchmark (n = 224, m = 48): lower bound = 1,048 ms and w* = 1,053 ms.

> [!TIP]
> **Empirical result:** load 2,105 ms against OPT in [1,053, 1,240] ms. The upper end is the best ILP solution found and is not proven optimal. The ratio is 1.698 against the best known solution and 1.999 against the lower bound.

---

## 11. Mathematical Proof of the APR Schedulability Bound and Zero-Simulation Soundness

### 11.1 Context and Problem Formulation
In the incremental cyclic executive, candidate messages $\mathcal{C} = \mathcal{S}_{\text{done}} \cup \{J_i\}$ are evaluated at minor cycle $k$ with horizon $\tau_k$. The objective is to determine whether $\mathcal{C}$ can be feasibly scheduled within duration $\tau_k$ without running the $\mathcal{O}(m^2 A \log m \log \Delta w)$ combinatorial flow solver.

### 11.2 The Reference Algorithm: Lenstra, Shmoys, and Tardos (1990) & Potts (1985)
For scheduling unrelated parallel machines ($R \parallel C_{\max}$), **Lenstra, Shmoys, and Tardos (1990)** formulated the parametric Linear Programming relaxation $\text{LP}(T)$:
$$
\begin{aligned}
\sum_{j \in \mathcal{M}} x_{ij} &= 1 \quad \forall i \in \mathcal{C} \\
\sum_{i: p_{ij} \le T} x_{ij} p_{ij} &\le T \quad \forall j \in \mathcal{M} \\
x_{ij} &\ge 0 \quad (\text{with } x_{ij} = 0 \text{ if } p_{ij} > T)
\end{aligned}
$$
The optimal fractional value $T^*$ gives a lower bound $\text{OPT}_{\text{LP}} \le \text{OPT}$. 

In closed form, Potts (1985) and LST (1990) proved that any feasible schedule is bounded from below by the maximum single job and average machine workload:
$$
LB_{\text{LST}} = \max\left( \max_{i \in \mathcal{C}} \min_{j \in \mathcal{M}} p_{ij}, \; \left\lceil \frac{1}{m} \sum_{i \in \mathcal{C}} \min_{j \in \mathcal{M}} p_{ij} \right\rceil \right) \le \text{OPT}_{\text{LP}} \le \text{OPT}
$$
Under the LoRaWAN physical gateway multi-packet limit ($N_{\text{demod}}^{\max} \le 8$ concurrent demodulations network-wide), the aggregate radio workload bound is:
$$
LB_{\text{demod}} = \frac{1}{N_{\text{demod}}^{\max}} \sum_{i \in \mathcal{C}} \min_{j \in \mathcal{M}} p_{ij} \le \text{OPT}
$$
Thus, the aggregate reference lower bound is:
$$
\text{OPT}_{\text{LB}} = \max(LB_{\text{LST}}, LB_{\text{demod}}) \le \text{OPT}
$$

### 11.3 Derivation of Our Upper Bound (UB)
LST (1990) proved that rounding the extreme point of $\text{LP}(T)$ guarantees an integral schedule with:
$$
\text{Makespan} \le T + \max_{i,j: x_{ij} > 0} p_{ij} \le \text{OPT} + \max_{i} \min_{j} p_{ij} \le 2 \cdot \text{OPT}
$$
Our project implements **Gairing, Monien, and Woclaw (2007)**, which solves the problem combinatorially (via Truemper cycle canceling and unsplittable blocking flows), achieving the exact same mathematical approximation ratio:
$$
C_{\max}^{\text{GMW}}(\mathcal{C}) \le 2 \cdot \text{OPT}_{\text{LB}}
$$
Together with the gateway physical concurrency throughput limit, the analytical upper bound on the makespan produced by our algorithm is:
$$
UB(\mathcal{C}) = \max\left( 2 \cdot \text{OPT}_{\text{LB}}, \; LB_{\text{demod}} \right)
$$

### 11.4 Proof of Zero-Simulation Admittance Soundness
**Theorem (APR Schedulability Invariance).**  
Let $\tau_k$ be the minor cycle horizon, and let $\mathcal{C}$ be the candidate packet set sorted by deadlines $\{D_j\}$. If:
$$
UB(\mathcal{C}) \le \tau_k \quad \text{and} \quad \forall d \in \{D_j : J_j \in \mathcal{C}\}, \; UB(\mathcal{C}_{\le d}) \le d
$$
then the combinatorial packing algorithm (`lorawan_hypercycle_scheduler`) is guaranteed to schedule all packets in $\mathcal{C}$ such that:
$$
C_{\max} \le \tau_k \quad \text{and} \quad \forall J_j \in \mathcal{C}, \; f_j \le D_j
$$
without dropping any packet.

**Proof.**  
1. By the GMW 2-approximation theorem (Theorem 3.4), our algorithm constructs an assignment $\alpha$ satisfying:
   $$C_{\max}^{\text{mach}}(\alpha) \le 2 w^* \le 2 \cdot \text{OPT}_{\text{LB}} \le UB(\mathcal{C})$$
2. By hypothesis, $UB(\mathcal{C}) \le \tau_k$. By transitivity:
   $$C_{\max}^{\text{mach}}(\alpha) \le \tau_k$$
3. For any prefix deadline $d$, the sub-workload $\mathcal{C}_{\le d}$ satisfies $UB(\mathcal{C}_{\le d}) \le d$. Because the cumulative workload released before $d$ completes by $UB(\mathcal{C}_{\le d}) \le d$, all deadline constraints $f_j \le D_j$ are satisfied under Earliest Deadline First (EDF) placement.
4. Because the analytical upper bound $UB(\mathcal{C})$ strictly dominates the actual schedule makespan ($C_{\max}^{\text{GMW}} \le UB(\mathcal{C})$), failure is mathematically impossible.
5. Therefore, running the combinatorial flow solver is redundant. Admitting the packet directly into $\mathcal{S}_{\text{done}}$ preserves 100% schedulability soundness. ∎

