# Core assignment scaling

The experiment measures how long the proposed assignment algorithm takes and how much airtime it places on its busiest machine. Each generated matrix has 48 machines (eight channels × SF7–SF12). A seeded draw sets each packet's minimum SF and application payload (20, 50, 100 or 200 bytes). This synthetic load study omits deadlines, demodulator contention, duty cycle and regional payload limits.

## Measured example

Two trials per size, base seed 2026, one worker. Runtime covers the assignment call. The reported ratio is the mean of the individual trial ratios to a lower bound on the optimal maximum load. That bound combines the core search threshold with the independent analytical lower bound.

| Offered packets | Mean maximum machine load (ms) | Mean load / lower bound | Mean assignment runtime (s) |
|---:|---:|---:|---:|
| 100 | 3,295.5 | 1.709 | 0.058 |
| 250 | 4,470.0 | 1.793 | 0.525 |

## Reproduction

```sh
python simulate_scaling.py --sizes 100 250 --runs 2 --workers 1 --seed 2026
python plot_scaling_results.py
```

The default size grid spans 100 to 10,000 packets. The simulation atomically checkpoints each completed size in `output/large_scale_simulation.json`. Rerunning with the same study version, seed, machine count and repetition count reuses completed sizes. The plotter writes `output/simulation_dashboard.png` with the means and population standard deviations of the completed sizes. Use `--out` on the simulator and `--json` and `--outdir` on the plotter for alternate paths.

The [deadline baseline comparison](baseline_comparison.md) covers scheduling with release times, deadlines and shared demodulators.
