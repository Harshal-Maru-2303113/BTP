# Hyperperiod and utilization study

## Experimental design

Each run uses one gateway, eight receivers, eight channels, SF7–SF12, 100-second frames, a two-second beacon, a five-second retry window, no SF shift, and 20% TDMA interference. Five seeds (17, 31, 42, 59, 73) generate independent test cases for each population. Each case is classified by its offered utilization after generation.

| Profile | Node counts | Periods in seconds | Observation |
|---|---|---|---|
| Full grid | 100, 250, 500, 750, 1000 | Uniform choice from the legal members of 100, 200, 400, 500, 1000, with one low-SF stream anchored at 100 | One exact least common multiple of the sampled periods |
| Unrestricted | 750, 1000 | Integer periods through 1000, subject to the SF-dependent floor and the 100-second anchor | 100 frames (10,000 seconds) |

The full-grid period distribution is an experimental choice. Its periods divide 2,000 seconds, so the scheduler can enumerate every release. Streams release synchronously at time zero, and each relative deadline equals its period. Consequently every packet released within the hyperperiod is due by its end. For unrestricted periods the simulation can end with packets still pending. Compare results within each profile because both traffic distribution and observation length can change between profiles.

## Primary unrestricted-period results

The node sweep and the two larger populations together cover 35 cases. The [offered-load summary](professor_utilization_bands.csv) groups all 35 after generation. Of the cases below low, low, medium and high utilization, respectively, 6/6, 16/19, 0/5 and 0/5 completed observation without a scheduling miss. The scheduler missed at least one deadline in 13 cases during the first 100 frames. The other 22 cases had no observed miss and their full-cycle outcome remains undetermined. The unrestricted rows in the table above describe the two supplemental populations.

The [retry-window energy sweep](professor_retry_energy.csv), [interference sweep](professor_fault_sweep.csv), [receiver sweep](professor_concurrency.csv) and [minimum-SF shift sweep](professor_rho_sweep.csv) give the seed-level measurements for the other simulation parameters.

## Full-hyperperiod results

Each run spans 2,000 seconds. All released packets reached their deadline or completed before observation ended. The scheduling column counts whole cases. The other columns give the median of five runs at each node count.

| Nodes | Cases with every packet scheduled on time | Offered utilization | Actual TDMA occupancy | Delivered by deadline | Radio J per delivery |
|---:|---:|---:|---:|---:|---:|
| 100 | 5/5 | 6.77% | 7.91% | 89.79% | 0.618 |
| 250 | 5/5 | 17.43% | 18.58% | 86.87% | 0.773 |
| 500 | 0/5 | 37.87% | 39.64% | 81.21% | 1.052 |
| 750 | 0/5 | 60.53% | 61.79% | 79.18% | 1.316 |
| 1,000 | 0/5 | 85.39% | 83.97% | 75.79% | 1.551 |

## Unrestricted-period results

The additional 750-node cases all landed in the medium band. Over 100 frames their median offered utilization was 43.48%, median occupancy was 88.78%, and median delivery was 85.17% at 1.369 J per delivery. The 1,000-node cases all landed in the high band. Their corresponding medians were 62.58%, 95.32%, 82.92%, and 1.630 J. Each of the ten cases had at least one packet expire before its first attempt.

## ACK timing

For a run with N nodes, the ACK payload occupies B = ceil(N / 8) bytes. The calibrated reservation is ceil(2B / 13) whole seconds, extrapolating the supplied SF4 example of 13 bytes in two seconds. This gives 2, 5, 10, 15 and 20 seconds for the five full-grid populations. The rule models reserved protocol time. A radio airtime or deployment claim would require the intended PHY parameters, packet overhead, and guard-time rule. The simulator accepts an explicit ACK duration with `--ack-seconds`.

The source experiment used SF12 for the downlink ACK and reports that a three-second reservation accommodates 600 nodes. The professor's SF4 example is the basis for this study. [LoRaHART, ECRTS 2025](https://drops.dagstuhl.de/storage/00lipics/lipics-vol335-ecrts2025/html/LIPIcs.ECRTS.2025.10.html)

## Adopted study assumptions

The primary model draws integer periods from 100 through 1,000 seconds subject to the SF-dependent floor. Primary scheduling, delivery and energy observations span 100 frames. The five-period grid supplies a separate, exactly enumerable full-cycle experiment. An observed scheduling miss disproves full-cycle success for that scheduler and case. A finite prefix without a miss leaves full-cycle success undetermined.

All runs with ACK use the bitmap reservation specified above unless an override is recorded. This is a fixed-SF4 simulation timing assumption calibrated to the provided example. Low offered utilization is [10%, 30%], medium is (30%, 60%], and high is above 60%. Values below 10% form a separate category. Classification follows generation.

[Primary unrestricted-period results and exact hyperperiod lengths](professor_unrestricted_cases.csv)

## Reading the results

- A case passes scheduling when every packet due during observation receives an on-time first attempt. A miss describes what happened under the implemented scheduler. A different schedule might serve the same case.
- Delivery is the number of packets delivered by deadline after retries, divided by all released packets. Interference may destroy a correctly scheduled transmission. Interference occupies the same selected TDMA seconds across all 48 channel/SF pairs, with the requested slot count rounded to the nearest whole second over observation.
- Offered utilization uses minimum-SF airtime over eight times the available TDMA time. Actual occupancy counts a TDMA second once whenever any legitimate uplink uses it. The adopted bands are below 10%, low from 10% through 30%, medium above 30% through 60%, and high above 60%.
- Energy is modeled network-wide end-device radio energy including beacons, uplinks, ACK listening, retries, backoff and sleep. Longer runs accumulate more total energy. Joules per delivered packet provide a normalized comparison.

Run `python benchmark_professor_hyperperiod.py` from the repository root, then `python summarize_professor_hyperperiod.py`. After an interrupted run, use `python benchmark_professor_hyperperiod.py --resume` with the same model and seeds. Inspect a single case with `python professor_baseline.py --nodes 100 --seed 17 --fault-seed 17 --alpha 0.2 --period-grid five-period --full-hyperperiod`.

[Individual runs](professor_hyperperiod.csv) · [Utilization bands](professor_hyperperiod_bands.csv) · [Comparison plot](professor_hyperperiod.png)
