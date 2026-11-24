# LoRaWAN Hypercycle Scheduler — Documentation Index

Welcome to the comprehensive technical documentation for the **LoRaWAN Hypercycle Real-Time Packet Scheduler** Bachelor's Thesis Project (BTP).

This folder (`repo_docs/`) contains modular, deep-dive documentation covering the algorithm, codebase architecture, mathematical proofs, domain specifications, experimental evaluation, and thesis deliverables.

---

For the slotted single-gateway experiments, start with the [study design and measured results](../output/professor_hyperperiod.md).

## 📚 Document Index

| # | Document | Description | Key Topics |
|:---:|---|---|---|
| **01** | [Project Overview](01_PROJECT_OVERVIEW.md) | High-level problem statement and solution summary | Problem definition, $R \parallel C_{\max}$, GMW 2007 base paper, quick start |
| **02** | [Architecture](02_ARCHITECTURE.md) | System structure, data flow, and module boundaries | Pipeline walkthrough, module dependency graph, directory layout |
| **03** | [Algorithm Deep Dive](03_ALGORITHM_DEEP_DIVE.md) | The complete 4-phase scheduling algorithm | Phase 1 (Truemper + Blocking Flow), Phase 1.5 (Energy Downshift), Phase 2 (EDF + Segment Tree), Phase 3 (Dropping) |
| **04** | [Data Structures](04_DATA_STRUCTURES.md) | Core classes, state schemas, and segment tree | `Packet`, `Machine`, `ScheduleEntry`, `SegmentTree` interval tree, Semtech ToA model |
| **05** | [Baselines & Evaluation](05_BASELINES_AND_EVALUATION.md) | Comparative evaluation against heuristics and OPT | Random, Greedy, Min-Min, Max-Min, ILP |
| **06** | [Configuration Reference](06_CONFIGURATION_REFERENCE.md) | `config.json` parameters and CLI flags | System hyperparameters, channel frequencies, SF configs, traffic patterns, CLI options |
| **07** | [Tests & Validation](07_TESTS_AND_VALIDATION.md) | Test suite and physical invariant checkers | Pytest suite, Invariant checkers (no overlap, demod $\le 8$, release, deadlines), brute-force verifier |
| **08** | [LoRaWAN Domain Knowledge](08_LORAWAN_DOMAIN.md) | Physical and protocol constraints of LoRaWAN | Orthogonality, gateway demodulator limit, duty cycle, Time-on-Air (ToA) analysis |
| **09** | [Key Theorems & Proofs](09_KEY_THEOREMS_AND_PROOFS.md) | Formal proofs of theoretical bounds | Upper bound proof ($C_{\max} \le 2 \cdot \text{OPT}$), Theorem 3.3/3.4, feasibility preservation |
| **10** | [Output Format Reference](10_OUTPUT_FORMAT.md) | File outputs, console format, and metrics | `schedule.json`, `stats.json`, logs, console reports, metric definitions |
| **11** | [Function Index](11_FUNCTION_INDEX.md) | API reference of all public functions and methods | Signatures, parameters, return types, and file locations across all modules |
| **12** | [Thesis & Deliverables](12_THESIS_AND_DELIVERABLES.md) | LaTeX thesis structure and deliverable artifacts | Chapter mapping (`main.tex`), published benchmarks, experimental results, bibtex |

---

## 🎯 Recommended Reading Paths

### 🔬 For Algorithmic & Theoretical Review
1. [01_PROJECT_OVERVIEW.md](01_PROJECT_OVERVIEW.md) — Problem abstraction and high-level bounds
2. [09_KEY_THEOREMS_AND_PROOFS.md](09_KEY_THEOREMS_AND_PROOFS.md) — 2-approximation theorem and proof chain
3. [03_ALGORITHM_DEEP_DIVE.md](03_ALGORITHM_DEEP_DIVE.md) — Combinatorial layers (Truemper & Blocking Flow)
4. [12_THESIS_AND_DELIVERABLES.md](12_THESIS_AND_DELIVERABLES.md) — LaTeX mapping and thesis contributions

### 💻 For Code Developers & Maintainers
1. [02_ARCHITECTURE.md](02_ARCHITECTURE.md) — Pipeline flow and module boundaries
2. [04_DATA_STRUCTURES.md](04_DATA_STRUCTURES.md) — State representations and Segment Tree
3. [11_FUNCTION_INDEX.md](11_FUNCTION_INDEX.md) — Comprehensive API reference
4. [06_CONFIGURATION_REFERENCE.md](06_CONFIGURATION_REFERENCE.md) — Configuration switches and flags
5. [07_TESTS_AND_VALIDATION.md](07_TESTS_AND_VALIDATION.md) — Verification suite and test execution

### 📡 For LoRaWAN / Systems Researchers
1. [08_LORAWAN_DOMAIN.md](08_LORAWAN_DOMAIN.md) — Physical PHY/MAC constraints, demodulator limits, ToA
2. [05_BASELINES_AND_EVALUATION.md](05_BASELINES_AND_EVALUATION.md) — Comparison against heuristics and ILP
3. [10_OUTPUT_FORMAT.md](10_OUTPUT_FORMAT.md) — Metric definitions and serialization schemas

---

## ⚡ Key Results & Guarantees at a Glance

* **Worst-case bound**: Machine load $\le 2 w^* \le 2 \cdot \text{OPT}$ for the packets of the last Phase 1 run (Gairing–Monien–Woclaw 2007).
* **Energy**: **5,894.3 mJ** (26.3 mJ/pkt), 12%–26% below the baselines at a higher makespan. Phase 1.5 reduced the initial assignment energy by 19.8%.
* **Empirical performance**: Load 2,145 ms against exact OPT of 1,238 ms on the standard benchmark, so 1.733× the exact optimum. Max-Min reaches 1,323 ms.
* **Demodulator limit**: $\Omega(t) \le 8$ simultaneous packets network-wide, enforced with a Segment Tree and re-checked by an event sweep.
* **Non-preemption**: No two transmissions overlap on any of the 48 logical machines.
