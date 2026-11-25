# Deadline scheduler comparison

Run `python run_baseline_comparison.py` to compare the proposed scheduler with the four policies below on the same configured packet set. Each baseline checks the packet's release time, deadline, feasible machines, scheduling horizon and the gateway's simultaneous demodulation limit.

| Baseline | Packet order | Machine selection |
|---|---|---|
| First-Fit (FF-Deadline) | Release time, then deadline | Scan machines in configuration order and use the first feasible placement. |
| Next-Fit (NF-Deadline) | Release time, then deadline | Start at the last machine that accepted a packet. Scan cyclically through at most one full pass. |
| Earliest Deadline First (EDF) | Deadline, then release time | Choose the feasible placement with the earliest finish. |
| Smallest SF First (SF-Greedy) | Deadline, then release time | Scan by increasing spreading factor, then channel, and use the first feasible placement. |

Packet ID breaks remaining packet-order ties. Compare on-time counts alongside maximum machine airtime, latest finish, scheduling time and modeled energy. Dropping a packet can decrease total energy and machine load. Energy per admitted packet also depends on which packets each method admits.

For controlled traffic experiments see the [deadline stress study](deadline_stress_study.md). For the assignment algorithm's bound and runtime see the [core scaling study](simulation_report.md).
