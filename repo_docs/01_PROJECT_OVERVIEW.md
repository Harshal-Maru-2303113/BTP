# Project Overview

## What This Project Is

**LoRaWAN Hypercycle Scheduler** — a Bachelor's Thesis Project (BTP) implementing a **combinatorial 2-approximation algorithm** for real-time packet scheduling in LoRaWAN networks.

### The Core Problem

Schedule **n** real-time LoRa packets across **m = 48** logical machines (8 channels × 6 spreading factors) to minimise the maximum machine load (makespan), subject to:

- **Unrelated processing times** — Time-on-Air depends on (payload, SF) via the Semtech SX1276 formula with 13 bytes of LoRaWAN header (from 62 ms on SF7/10 B to 2794 ms on SF12/50 B, rounded up to integer ms)
- **Deadline constraints** — each packet must finish before its deadline
- **Non-preemption** — no two transmissions overlap on the same (SF, channel) pair
- **Gateway demodulation limit** — at most 8 concurrent transmissions network-wide (configurable)
- **Duty cycle** — ToA ≤ 1% of the device period (configurable)

This is formally the **R || C_max** problem (scheduling on unrelated parallel machines to minimize makespan), which is NP-hard.

### The Solution

A 4-phase algorithm:

| Phase | What It Does | Guarantee |
|---|---|---|
| **Phase 1** | 2-Approximation makespan minimisation using Gairing–Monien–Woclaw (2007) | C_max ≤ 2w* ≤ 2 · OPT(Phase 1 packets) |
| **Phase 1.5** | Greedy capacity-constrained energy downshifting | Energy does not increase; load stays ≤ 2w* |
| **Phase 2** | Per-machine EDF timeline + segment tree for demod tracking + deadline-aware repair | Non-preemption + Ω(t) ≤ 8; load stays ≤ 2w* |
| **Phase 3** | Priority-based drop of a violator or its blocker | Terminates; load stays ≤ 2w* |

### Key Results

- **Theoretical guarantee**: Machine load ≤ 2w* ≤ 2 × OPT of the packets in the last Phase 1 run. Checked against exhaustive search on 6,000 random small instances.
- **Full workload** (`run_baseline_comparison.py`, all 224 packets):
  - Machine load: **2,105 ms**. OPT is in [1,053, 1,240] ms, where 1,240 is the best ILP solution found and is not proven optimal.
  - Ratio 1.698 against the best known solution, 1.999 against the lower bound.
  - Max-Min: 1,323 ms; Greedy: 1,338 ms; Min-Min: 1,452 ms. The heuristics have the lower makespan on this instance.
  - Energy: **5,922.7 mJ** (26.4 mJ/pkt) against 6,632–7,458 mJ for the baselines. Most of this comes from Phase 1; Phase 1.5 saves 22.4 mJ (0.4%).
- **End-to-end** (`main.py`):
  - Period mode (default): 224 of 224 scheduled, timeline span 90,150 ms.
  - Slack mode (stress): 80 of 224 scheduled, 144 dropped, load 864 ms, timeline span 90,088 ms.

---

## Base Paper

> M. Gairing, B. Monien, A. Woclaw, *"A faster combinatorial approximation algorithm for scheduling unrelated parallel machines"*, Theoretical Computer Science 380, 2007, pp. 87–99.

This paper provides the core algorithmic framework (binary search + Unsplittable-Truemper + Unsplittable-Blocking-Flow). The BTP extends it with LoRaWAN-specific constraints (EDF timeline, segment tree demod tracking, priority-based dropping).

---

## Quick Start

```bash
# Run the simulation
python main.py

# Run with ILP comparison
python main.py --ilp

# Run with Cyclic Executive Mode (minor cycles + packet carryover buffer)
python main.py --cyclic

# Run tests
python -m pytest tests/ -v

# Run baseline comparison
python run_baseline_comparison.py

# Run stress tests
python run_stress_test.py

# Run large-scale simulation (100 to 10,000 packets)
python simulate_scaling.py
```

### Dependencies

- **Python 3.8+**
- **No external packages** required for core simulation
- **Optional**: `PuLP` plus a solver for ILP comparison, `numpy`/`matplotlib` for plotting, `pytest` for tests
- See `requirements.txt`

