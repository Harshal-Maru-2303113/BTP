# Deadline-aware scheduler evaluation

The cyclic project scheduler is compared with four baselines.

| Baseline | Packet and machine selection |
|---|---|
| First-Fit | Process releases in order and scan eligible machines from the beginning for each packet. |
| Next-Fit | Process releases in order and resume the circular scan at the last successful machine. Wrap once, and keep the cursor when a packet is dropped. |
| Earliest Deadline First (EDF) | Process earlier deadlines first and select the feasible machine with the earliest completion. |
| SF-Greedy | Process earlier deadlines first and try machines in increasing spreading factor, then channel order. |

All placements check release, deadline, horizon, machine availability and receiver limit. Modeled energy covers the scheduled set, which can differ across algorithms.

[Comparison protocol](../baseline_comparison.md) · [Stress study](../deadline_stress_study.md) · [Scaling study](../simulation_report.md)
