# Results for 10,000 offered packets

Each cell summarizes three paired traffic seeds (17, 42 and 73). Values are medians, including the median of per-seed critical admission percentages. Runtime is process CPU seconds for the complete schedule. A dash means no completed schedule within the budget. See the companion study for workload definitions.

## Staggered

| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Cyclic | 0/3 | — | — | — | — | — |
| First-fit | 3/3 | 9,945 | 99.70% | 1.14 | 29.64 | 199,977 |
| EDF | 3/3 | 9,997 | 100.00% | 2.25 | 26.88 | 163,978 |
| LTF | 3/3 | 9,997 | 100.00% | 1.46 | 26.90 | 140,742 |
| STF | 3/3 | 9,997 | 100.00% | 1.34 | 26.88 | 128,114 |
| SF-first | 3/3 | 9,963 | 99.75% | 1.21 | 26.88 | 199,977 |
| Priority EDF | 3/3 | 9,997 | 100.00% | 2.11 | 26.88 | 163,691 |
| Cyclic (180 s retry) | 3/3 | 9,707 | 100.00% | 65.49 | 27.95 | 95,219 |

## Weak Links

| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Cyclic | 3/3 | 8,836 | 94.37% | 7.86 | 34.44 | 200,040 |
| First-fit | 3/3 | 9,519 | 95.96% | 0.77 | 36.81 | 367,520 |
| EDF | 3/3 | 9,825 | 98.09% | 1.67 | 36.37 | 278,890 |
| LTF | 3/3 | 8,845 | 89.89% | 1.07 | 35.83 | 242,921 |
| STF | 3/3 | 8,547 | 86.47% | 0.66 | 33.16 | 194,762 |
| SF-first | 3/3 | 9,692 | 97.67% | 0.74 | 36.09 | 370,770 |
| Priority EDF | 3/3 | 9,823 | 98.09% | 1.70 | 36.37 | 278,643 |

## Alarm Groups

| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Cyclic | 3/3 | 4,800 | 96.02% | 5.50 | 26.14 | 129,700 |
| First-fit | 3/3 | 4,260 | 41.43% | 0.68 | 27.49 | 134,880 |
| EDF | 3/3 | 4,850 | 47.62% | 0.99 | 25.99 | 128,150 |
| LTF | 3/3 | 5,130 | 53.23% | 0.73 | 25.63 | 141,330 |
| STF | 3/3 | 5,100 | 49.25% | 0.88 | 24.69 | 129,150 |
| SF-first | 3/3 | 4,740 | 48.10% | 0.79 | 26.31 | 134,880 |
| Priority EDF | 3/3 | 4,860 | 94.76% | 0.96 | 25.88 | 128,820 |

## Large Payload

| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Cyclic | 3/3 | 3,660 | 91.79% | 5.83 | 33.76 | 183,120 |
| First-fit | 3/3 | 2,910 | 30.77% | 0.68 | 39.08 | 240,000 |
| EDF | 3/3 | 3,700 | 38.46% | 1.01 | 33.37 | 240,440 |
| LTF | 3/3 | 3,950 | 42.37% | 0.88 | 32.71 | 248,600 |
| STF | 3/3 | 4,220 | 41.33% | 0.95 | 29.71 | 223,690 |
| SF-first | 3/3 | 3,640 | 37.95% | 0.78 | 33.90 | 244,340 |
| Priority EDF | 3/3 | 3,720 | 91.79% | 0.98 | 33.35 | 240,600 |

## Synchronized

| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Cyclic | 0/3 | — | — | — | — | — |
| First-fit | 3/3 | 10,000 | 100.00% | 1.32 | 29.89 | 199,940 |
| EDF | 3/3 | 10,000 | 100.00% | 10.13 | 26.90 | 107,070 |
| LTF | 3/3 | 10,000 | 100.00% | 9.80 | 26.90 | 106,640 |
| STF | 3/3 | 10,000 | 100.00% | 6.13 | 26.90 | 106,640 |
| SF-first | 3/3 | 10,000 | 100.00% | 4.79 | 26.90 | 199,930 |
| Priority EDF | 3/3 | 10,000 | 100.00% | 10.46 | 26.90 | 107,050 |

## Controlled channel eligibility experiment

Median count scheduled by deadline. Each competing baseline sees the entire horizon. Only the cyclic scheduler uses minor frames.

| One-channel share among second devices | Cyclic 100 ms | Cyclic 200 ms | Cyclic 500 ms | EDF | Priority EDF | Scarcity-first |
|---|---:|---:|---:|---:|---:|---:|
| 0% | 10,000 | 10,000 | 4,500 | 10,000 | 10,000 | 10,000 |
| 50% | 8,830 | 9,540 | 5,110 | 8,830 | 8,830 | 10,000 |
| 100% | 7,610 | 9,400 | 5,640 | 7,610 | 7,610 | 10,000 |
