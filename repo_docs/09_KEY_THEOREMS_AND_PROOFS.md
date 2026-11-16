# Key Theorems & Proof Chain

## Complete Proof Chain

```
Lemma 2.2 (Load Invariance)
  └── Theorem 2.3 (Blocking Property, O(m·A))
        └── Lemma 3.1 (Path Gain Invariant γ(W) ≥ 1)
              └── Lemma 3.2 (Lower Bound from Flow Decomposition)
                    └── Theorem 3.3 (OPT ≥ w+1 Certificate, O(m²·A·log m))
                          └── Theorem 3.4 (2-Approximation via Binary Search)
                                └── Extension (Phases 1.5, 2, 3 keep load ≤ 2w*)
```

---

## Theorem 3.4 (The Main Result)

**Statement**: The algorithm computes assignment α with Cost(P, α) ≤ 2 · OPT(P).

**Proof sketch**:
1. Binary search finds critical w* where:
   - Truemper(w*-1) fails → OPT ≥ w* (by Theorem 3.3)
   - Truemper(w*) succeeds → M⁺ = ∅ → all loads ≤ 2w*
2. Therefore: Cost(P, α) ≤ 2w* ≤ 2 · OPT(P)
3. If w* = w_min, then OPT ≥ w* directly from the definition of w_min

The implementation also has two failure exits that Theorem 3.3 does not cover (no progress on a zero-distance graph, iteration cap). They are tested against exhaustive search, not proven.

---

## Theorem 3.3 (Lower Bound Certificate)

**Statement**: If Truemper terminates with M⁺ ≠ ∅, then OPT(P) ≥ w + 1.

**Two termination cases**:

### Case I: No path from M⁺ to M⁻
- All machines reachable from M⁺ have load ≥ w+1
- Some have load ≥ 2w+1
- By Lemma 3.2 with gain ≥ 1: OPT(Γ) ≥ (1/b)·(w+1+w/m)
- Since b = 1+1/m: this equals w + m/(m+1) > w
- Since OPT is integer: OPT ≥ w+1

### Case II: Potential ceiling reached (π(u) ≥ log_b(m) for u ∈ M⁺)
- Path gain from u to M⁻: γ(W) ≥ b^(log_b(m)) = m
- If OPT ≤ w, need to redistribute ≥ w+1 from u
- With gain ≥ m, destination machines receive total ≥ (w+1)·m/b
- At least one machine gets load > w → contradiction
- Therefore OPT ≥ w+1

---

## Lemma 3.1 (Path Gain Invariant)

**Statement**: γ(W) ≥ 1 for every path from M⁺ to any machine.

**Key insight**: Restricting reassignments to paths from M⁺_min (minimum potential machines in M⁺) is **essential** for maintaining this invariant. Without this restriction, the inequality γ(W_{k,v}) ≥ x·y would fail.

---

## Lemma 2.2 (Load Invariance under Blocking Flow)

After Unsplittable-Blocking-Flow:
1. M⁻ loads never decrease (sinks only receive)
2. M⁰ loads stay in [w+1, 2w] (intermediate: receive and give)
3. M⁺ loads never increase (sources only give)

---

## Phase 1.5 Energy Downshifting Preserves the Guarantee

**Theorem**: Let $\alpha^*$ be the assignment produced by Phase 1.5 (Energy-Optimal Downshift). Then:
$$C_{\max}^{\text{mach}}(\alpha^*) \le 2 \cdot \text{OPT}(P)$$
for P over the Phase 1 packets, and
$$\sum_{i} E(i, \alpha^*(i)) \le \sum_{i} E(i, \alpha(i))$$

**Proof**:
1. By Theorem 3.3, the critical threshold found by binary search satisfies $\text{OPT}(P) \ge w^*$.
2. Phase 1.5 enforces the hard capacity constraint on every machine $j \in \mathcal{M}$:
   $$\delta_j(P, \alpha^*) = \sum_{i: \alpha^*(i) = j} p_{ij} \le 2 w^*$$
3. Therefore:
   $$C_{\max}^{\text{mach}}(\alpha^*) = \max_{j \in \mathcal{M}} \delta_j(P, \alpha^*) \le 2 w^* \le 2 \cdot \text{OPT}(P)$$
4. Since the initial Phase 1 assignment $\alpha$ satisfies $\delta_j \le 2 w^*$, the feasible set is non-empty. Every reassignment made by Phase 1.5 satisfies $\Delta E = E[i][\alpha(i)] - E[i][j'] \ge 0$.
5. Thus, the total radio energy does not increase, and the load bound holds.

---

## Cyclic Executive Scheduling Preserves the 2-Approximation and RF Invariants

**Theorem**: Under the Cyclic Executive Wrapper with minor frames $k \in \{0, \dots, K-1\}$ and inter-cycle carryover:
$$C_{\max}^{(k)} \le 2 w_k^* \le 2 \cdot \text{OPT}_k \quad \text{and} \quad C_{\max}^{(k)} \le \tau_k$$
where $\text{OPT}_k$ covers the packets of the last Phase 1 run in frame $k$, and for all $t \in [0, H]$:
$$\Omega(t) \le 8$$
with zero overlaps on any machine.

**Proof**:
1. Each frame runs Phase 1, 1.5, 2 and 3 with horizon $\tau_k$, which gives the first bound as in the non-cyclic case.
2. $C_{\max}^{(k)} \le \tau_k$ holds because every transmission is placed inside the frame. It does not follow from $2\,\text{OPT}_k$, which can exceed $\tau_k$.
3. Frames are disjoint in time, so overlap and demod limits in each frame hold globally.
4. Deferred packets are admitted only if $t_{k+1} + \min_j p_{ij} \le D_i$, and every placement checks its deadline against the original deadline.

---

## Proven Lower Bound on OPT

**Theorem**: With $a_i = \min_j p_{ij}$, $r_j = \max_i a_i / p_{ij}$ over finite entries, and $F_j$ the total time of jobs whose only usable machine is $j$:
$$\text{OPT} \ge \max\left(\max_i a_i,\; \max_j F_j,\; \left\lceil \frac{\sum_i a_i}{\sum_j r_j} \right\rceil\right)$$

**Proof**: The first two terms are immediate. For fractional $x$ with loads at most $L$: $\sum_i a_i = \sum_{ij} x_{ij} a_i \le \sum_j r_j \sum_i x_{ij} p_{ij} \le L \sum_j r_j$.

If the bound exceeds $H$, some packet must drop. Otherwise nothing is proven. The earlier "a priori certificate" $X_{\text{tight}}$ was false and has been removed; see `upper_bound_proof.md` §10.

---

## Dropping Preserves the Guarantee (§7.2)

When a packet J* is dropped from assignment α:
- δ_j' = δ_j - p_{J*,j} ≤ δ_j ≤ 2w* (load can only decrease)
- So C_max(α') ≤ 2w* ≤ 2 · OPT(J_P1), where J_P1 is the set of the last Phase 1 run
- This does **not** give C_max(α') ≤ 2 · OPT(J'), because OPT(J') can be much smaller than w*
- If Phase 1 re-runs: it produces a fresh assignment for the reduced set

---

## Important Distinctions

### Machine Load Makespan vs Timeline Span
- **C_max^mach = max_j δ_j** — the 2-approximation applies to THIS
- **C_max^time = max_i f_i** — latest finish time on the timeline
- Relationship for scheduled packets: C_max^mach ≤ C_max^time ≤ H

The timeline span accounts for release time offsets, serialization gaps, and demod-aware shifting, making it larger than the pure load makespan.

### Lower Bound (3/2 hardness)
Lenstra, Shmoys & Tardos (1990) proved no polynomial algorithm can achieve ratio < 3/2 unless P = NP. The 2-approximation is thus within a factor 4/3 of the best possible.
