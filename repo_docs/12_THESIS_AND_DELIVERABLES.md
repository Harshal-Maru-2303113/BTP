# Thesis & Deliverables

## Academic Thesis (main.tex → main.pdf)

An academic BTP report covering:

### Sections

1. **System Model and Problem Statement** (§1)
   - Network/hardware model (8 channels × 6 SFs = 48 machines)
   - Traffic model (harmonic periodic, real-time deadlines)
   - ToA matrix formulation (Semtech SX1276)
   - Problem formulation (R || C_max)
   - Machine load makespan vs timeline calendar span distinction

2. **Combinatorial 2-Approximation on Unrelated Machines** (§2)
   - Generalized unsplittable flow formulation
   - Residual network and machine partitioning (M⁺, M⁰, M⁻)
   - Gain rounding and Truemper's logarithmic transformation
   - Node potentials and reduced cost optimality

3. **Algorithmic Mechanics and Theoretical Proofs** (§3)
   - Inner loop: Unsplittable-Blocking-Flow (Algorithm 1, Theorem 2.3)
   - Outer loop: Unsplittable-Truemper (Algorithm 2, Theorem 3.3)
   - Binary search and 2-approximation theorem (Theorem 3.4)
   - Formal pseudocode for all 3 algorithms

4. **LoRaWAN Hypercycle Scheduling with Hardware Constraints** (§4)
   - Gateway demodulation constraint (8 concurrent)
   - Phase 1.5: Capacity-constrained energy downshifting
   - Per-machine EDF timeline with segment tree and repair
   - Complete Algorithm 3 pseudocode

5. **Proven Lower Bound on OPT** (§5)

6. **Time Complexity Analysis** (§6)
   - Phase-by-phase breakdown
   - Overall bound: O(m²·A·log m·log Δw + (k_drop+1)·T_pass)

7. **Experimental Validation** (§7)
   - Ratio: 2145/1238 = 1.733 against exact OPT
   - Comparison with heuristics
   - Demodulation occupancy: peak 8/8
   - Radio energy analysis and drop behaviour

8. **Conclusion and Future Work** (§8)
   - Dynamic TPC, runtime slack reclamation, (m,k)-firm deadlines

### LaTeX Structure
- `main.tex` — main document
- `preamble.tex` — packages, macros, formatting
- `refr.bib` — bibliography (Gairing et al., Semtech, Graham, etc.)
- `IEEEtran.bst` — IEEE bibliography style
- `presentation.tex` — Beamer slides

To generate PDFs locally with a LaTeX installation, run `latexmk -pdf main.tex` and `latexmk -pdf presentation.tex` from the repository root.

---

## Documentation Deliverables

| File | Content |
|---|---|
| `upper_bound_proof.md` | Proof of the 2-approximation upper bound |
| `baseline_comparison.md` | Detailed baseline analysis + 5-suite stress test results |
| `simulation_report.md` | Recorded large-scale simulation results (n=100 to 6,000) |
| `input.md` | System input and configuration guide |
| `output.md` | Output specifications and metric verification |
| `README.md` | Project overview, experiment entry points and quick start |

---

## Key Numbers for Presentations

### End-to-End Pipeline Benchmark (main.py)
| Metric | Period mode (default) | Slack mode |
|---|---|---|
| Total packets generated | 224 | 224 |
| Packets scheduled | 224 (100%) | 80 (35.71%) |
| Packets dropped | 0 | 144 (64.29%) |
| Timeline calendar span | 90,150 ms | 90,088 ms |
| Machine load makespan | **2,145 ms** | 848 ms |
| Peak concurrent demod | 8 / 8 | 8 / 8 |
| Scheduler execution time | ~0.5–0.8 s | ~2 s |

### Full Workload Allocation Benchmark (run_baseline_comparison.py)
| Metric | Value | Context |
|---|---|---|
| Workload | 224 packets | All packets across 48 machines |
| Critical threshold $w^*$ | 1,075 ms | $\text{OPT} \ge 1{,}075$ ms |
| 2-Approx makespan | **2,145 ms** | All machines $\le 2w^*$ |
| Best ILP solution found | **1,240 ms** | Not proven optimal (60 s limit) |
| **Ratio** | **1.733** to exact OPT | |
| Best heuristic | 1,323 ms (Max-Min) | Lower makespan than the 2-approximation |
| **Total radio energy (2-Approx)** | **5,894.3 mJ** | Lowest of all five algorithms |
| Baseline energy overhead | +12.0% to +25.9% | Heuristics use higher SFs to lower makespan |
| Hardness lower bound | 3/2 (1.50×) | Lenstra, Shmoys & Tardos (1990), unless P = NP |

---

## References Used in the Project

1. **Gairing, Monien, Woclaw (2007)** — Base 2-approximation algorithm (TCS)
2. **Semtech SX1276 Datasheet §4.1.1.7** — LoRa Modem Designer's Guide (exact ToA formula)
3. **Casals, Mir, Vidal, Gomez (2017)** — "Modeling the Energy Performance of LoRaWAN", Sensors 17(10):2364 (state structure)
4. **Bouguera et al. (2018)** — "Energy Consumption Model for Sensor Nodes Based on LoRa and LoRaWAN", Sensors 18(7):2104
5. **Graham (1966)** — List scheduling bounds
6. **Ibarra & Kim (1977)** — Min-Min, Max-Min heuristics
7. **Braun et al. (2001)** — Comparison of 11 static heuristics
8. **Lenstra, Shmoys & Tardos (1990)** — 2-approx via LP rounding; 3/2 hardness lower bound

