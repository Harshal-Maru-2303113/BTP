# Algorithm Deep Dive

## The 3-Phase Algorithm

### Phase 1: 2-Approximation Makespan Minimisation

**Goal**: Find an assignment α of packets to machines such that max machine load ≤ 2 · OPT.

#### Layer 1: Binary Search (`binary_search.py`)

- Search over candidate makespan `w` in `[w_min, w_max]`
- `w_min = max(max_i min_j P[i][j], ceil(sum(min_j P[i][j]) / m))`
- `w_max = min(H_ms, sum(min_j P[i][j]))`: all jobs on their fastest machines have load at most this sum, so it bounds OPT
- For each candidate `w`, call Unsplittable-Truemper
- If Truemper succeeds (M⁺ = ∅): record best and try lower w
- If Truemper fails: OPT ≥ w + 1, try higher w
- Returns `(alpha, w_star)` — best assignment and critical threshold

#### Layer 2: Unsplittable-Truemper (`truemper.py`)

- **Input**: n, m, P, C (cost matrix), w, b (rounding base)
- **Initial assignment**: Each job to its min-ToA feasible machine (among those with P[i][j] ≤ w)
- **Node potentials**: π_mach[j] = 0, π_job[i] = C[i][α(i)]
- **Main loop** (at most O(m·log_b(m)) iterations):
  1. Compute M⁺ (loads ≥ 2w+1) and M⁻ (loads ≤ w)
  2. If M⁺ = ∅ → **success**, return α
  3. If any M⁺ potential ≥ log_b(m) → **fail** (OPT ≥ w+1)
  4. Run **Dijkstra** on reversed residual graph (reduced costs) to find shortest distances to M⁻
  5. If no M⁺ machine reaches M⁻ → **fail**
  6. Update potentials: π ← π + d. Nodes that cannot reach a sink add the largest finite d, which keeps reduced costs ≥ 0
  7. Build **admissible graph** (zero reduced cost edges)
  8. Restrict to subgraph reachable from M⁺_min (lowest-potential M⁺ machines)
  9. Call **Unsplittable-Blocking-Flow** on this subgraph
  10. Recompute loads

#### Layer 3: Unsplittable-Blocking-Flow (`blocking_flow.py`)

- **Input**: n, m, α, loads, admissible adjacency, P, w
- Works in phases (at most m phases):
  1. Compute **BFS heights** from M⁻ in admissible graph
  2. Find **helpful machines**: j ∈ M⁺ with h(j) < ∞ and load ≥ w+1+P[s(j)][j]
  3. Pick helpful machine of minimum height
  4. Build **helpful path**: alternating machine-job-machine sequence
     - Terminal machine must stay ≤ 2w after receiving
     - Intermediate machines must stay in [w+1, 2w] after swap
  5. **Push** jobs along the path: reassign each job to the next machine
  6. Update adjacency (reverse edge directions)
  7. Repeat until no more helpful machines or M⁺/M⁻ empty

#### Supporting: Graph Utilities (`graph_utils.py`)

- `compute_loads(n, m, P, alpha)` — machine loads from assignment
- `dijkstra_to_sinks(...)` — multi-source Dijkstra on reversed residual with reduced costs
- `build_admissible_graph(...)` — extract zero-reduced-cost edges
- `bfs_heights(...)` — BFS hop distances to sinks for level graph
- `get_admissible_successors(u, adj, h)` — successors with h(u) = h(v) + 1

---

### Phase 1.5: Capacity-Constrained Energy Downshifting (`energy_optimizer.py`)

**Goal**: Lower total radio energy $\sum_i E[i][\alpha(i)]$ by moving packets to lower spreading factors, **subject to keeping the makespan bound**.

- Considers each packet and each target machine $j'$ with $P[i][j'] \le w^*$ and $\delta_{j'} + P[i][j'] \le \min(2w^*, H)$.
- Applies moves with $\Delta E > 0$, largest first, updating loads as it goes.
- Same-SF moves with equal energy level the load when the gain is over 10 ms. They are counted as `rebalance_moves` and save no energy.
- **Invariant**: every move keeps the target load ≤ $2w^*$, and it lowers the source load, so $\max_k \delta_k \le 2w^* \le 2 \cdot \text{OPT}$.
- **Effect**: Phase 1 starts each job on its fastest machine, so little is left to save. On the benchmark: 3 downshifts, 120 rebalances, 22.4 mJ saved (0.4%). Greedy moves give no optimality guarantee for energy.

---

### Phase 2: EDF Timeline with Demod Tracking (`lorawan_scheduler.py`)

**Goal**: Place packets on the timeline respecting release times, deadlines, per-channel non-preemption, and the 8-demod constraint.

- Group packets by assigned machine
- Each machine runs non-preemptive EDF: among packets already released at its cursor, the earliest deadline goes next; if none is released, the earliest release goes next
- Use a **min-heap** to interleave placement across all machines (earliest start first)
- For each packet:
  1. Compute start = max(cursor, release_time)
  2. If the window holds a full slot, `last_at_least` returns the last one and start jumps past it
  3. If no start finishes by min(deadline, H), **repair**: move to the machine with the earliest feasible finish among those with P ≤ w* and load + P ≤ min(2w*, H)
  4. If no machine works, the packet is a **violator**
  5. Otherwise: place packet, update segment tree with range_add, advance cursor

The **segment tree** (`segment_tree.py`) is a max segment tree with lazy propagation:
- `range_add(l, r, val)` — increment every slot in [l, r]
- `range_max(l, r)` — query maximum in [l, r]
- `last_at_least(l, r, v)` — last position in [l, r] holding at least v
- Size: H_ms = 100,000 slots (one per millisecond)

---

### Phase 3: Priority-Based Dropping (`lorawan_scheduler.py`)

**Goal**: Remove infeasible packets while preserving the most important ones.

- If Phase 2 reports violators, drop the lowest by `(priority, -deadline, id)` among the violators and the scheduled packets that block them
- A blocker is a scheduled packet that overlaps the violator's window on a machine the violator could use, or on any machine if all demod paths are full in that window
- After dropping, **retry Phase 2** with the pruned assignment, without re-running Phase 1
- If makespan > H after Phase 1: drop the lowest-priority candidate and re-run Phase 1
- This is a heuristic: it does not guarantee a maximal scheduled set

---

### Phase 4 (Executive Layer): Hierarchical Cyclic Executive & Carryover Buffer (`cyclic_hypercycle_wrapper.py`)

**Goal**: Partition the major hypercycle $H$ into $K$ minor operational dispatch frames $\tau_k$ (which can be of **same length** $\tau$ or **different lengths** $\tau_0, \dots, \tau_{K-1}$ summing to $H$) and recover transiently dropped packets in subsequent cycles if their deadlines permit.

1. **Macro / Micro Hierarchy**:
   - $H = \text{lcm}(T_k)$ is the repeating macro-horizon.
   - **Homogeneous (Uniform) Frames**: $\tau_k = \tau$ for all $k$, with $H = K \cdot \tau$ ($H \pmod \tau = 0$).
   - **Heterogeneous (Variable-Length) Frames**: durations $\tau_k > 0$ can vary per frame, satisfying $\sum_{k=0}^{K-1} \tau_k = H$, defining execution windows $[t_k, t_{k+1})$.
2. **Carryover Queue with Slack Viability**:
   - For periodic LoRaWAN sensor traffic, $D_i = r_i + T_i$.
   - When $T_i > \tau_k$, a packet dropped in frame $k$ has valid remaining slack.
   - It is carried over to frame $k+1$ if and only if $t_{k+1} + \min_j p_{ij} \le D_i$, $\text{hops} + 1 \le h_{\max}$, and $t_{k+1} < H$.
   - Packets failing this check are unrecoverable hard drops.
3. **Priority Escalation**:
   - Carried packets receive boosted priority: $\Pi'_i = \Pi_i + \text{hops} \cdot \Delta_{\Pi}$ to prevent starvation and bound latency.
4. **2-Approximation in Each Frame**:
   - In every minor frame $k$, $C_{\max}^{(k)} \le 2 w_k^* \le 2 \cdot \text{OPT}_k$, where $\text{OPT}_k$ covers the last Phase 1 run in that frame. $C_{\max}^{(k)} \le \tau_k$ comes from the scheduler's drop check, not from the bound.
   - Since frame windows $[t_k, t_{k+1})$ are temporally disjoint, per-channel non-preemption and gateway demodulation occupancy $\Omega(t) \le 8$ hold globally over all $t \in [0, H]$.

---

## The Cost Matrix (Truemper's Logarithmic Transformation)

```
b = 1 + 1/m       (rounding base, e.g., 1.0208 for m=48)
C[i][j] = floor(log_b(P[i][j]))
```

This logarithmic transform converts multiplicative gains into additive costs, enabling shortest-path-based primal-dual optimisation while introducing at most 1/m relative error per edge.

---

## Key Invariants Maintained by the Algorithm

1. **Assignment feasibility**: P[i][α(i)] ≤ w for all jobs i (checked when `check_invariants` is on)
2. **Reduced-cost optimality**: c^π(u,v) ≥ 0 for all residual edges (checked when `check_invariants` is on)
3. **Load partition**: After blocking flow, M⁻ loads ↑, M⁰ stays in [w+1, 2w], M⁺ loads ↓
4. **Path gain invariant**: γ(W) ≥ 1 for all paths from M⁺ to any machine (proved via potentials from M⁺_min)
5. **Lower bound certificate**: If Truemper fails → OPT ≥ w + 1

---

## Time Complexity Summary

| Component | Complexity |
|---|---|
| ToA matrix | O(n·m) |
| Dijkstra (per Truemper iteration) | O(A·log(n+m)) |
| Blocking flow (inner loop) | O(m·A) |
| Truemper (outer loop) | O(m²·A·log m) |
| Binary search | O(log Δw) calls |
| **Phase 1 total** | **O(m²·A·log m·log Δw)** |
| Phase 2 single pass, worst case | O(H + n² + m·n²·log H) |
| Phase 2 single pass, no congestion or repair | O(H + n² + n·log H) |
| Phase 3 (k drops) | k × Phase 2 pass |
| **For fixed m=48** | **O(n·log Δw + (k+1)·(H + n²·log H))** |

log Δw grows with n, and measured Phase 1 time grows with a log-log slope of about 1.7 on the benchmark traffic.
