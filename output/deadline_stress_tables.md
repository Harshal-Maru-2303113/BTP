# Results for 10,000 offered packets

Each cell summarizes three paired traffic seeds (17, 42 and 73). Values are medians, including the median of per-seed critical admission percentages. Runtime is process CPU seconds for the complete schedule. A dash means no completed schedule within the budget. See the companion study for workload definitions.

## Staggered

| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Cyclic | 0/3 | — | — | — | — | — |
| First-Fit | 3/3 | 9,945 | 99.70% | 2.08 | 29.64 | 199,977 |
| Next-Fit | 3/3 | 9,980 | 99.90% | 0.36 | 27.74 | 98,930 |
| EDF | 3/3 | 9,997 | 100.00% | 4.03 | 26.88 | 163,978 |
| SF-Greedy | 3/3 | 9,963 | 99.75% | 2.32 | 26.88 | 199,977 |
| Cyclic (180 s retry) | 3/3 | 9,707 | 100.00% | 66.73 | 27.95 | 95,219 |

## Weak Links

| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Cyclic | 3/3 | 8,836 | 94.37% | 13.16 | 34.44 | 200,040 |
| First-Fit | 3/3 | 9,519 | 95.96% | 1.44 | 36.81 | 367,520 |
| Next-Fit | 3/3 | 9,226 | 92.64% | 0.88 | 39.44 | 238,266 |
| EDF | 3/3 | 9,825 | 98.09% | 3.13 | 36.37 | 278,890 |
| SF-Greedy | 3/3 | 9,692 | 97.67% | 1.33 | 36.09 | 370,770 |

## Alarm Groups

| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Cyclic | 3/3 | 4,800 | 96.02% | 6.71 | 26.14 | 129,700 |
| First-Fit | 3/3 | 4,260 | 41.43% | 0.74 | 27.49 | 134,880 |
| Next-Fit | 3/3 | 4,200 | 41.43% | 0.68 | 27.67 | 101,036 |
| EDF | 3/3 | 4,850 | 47.62% | 1.10 | 25.99 | 128,150 |
| SF-Greedy | 3/3 | 4,740 | 48.10% | 0.90 | 26.31 | 134,880 |

## Large Payload

| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Cyclic | 3/3 | 3,660 | 91.79% | 6.73 | 33.76 | 183,120 |
| First-Fit | 3/3 | 2,910 | 30.77% | 0.78 | 39.08 | 240,000 |
| Next-Fit | 3/3 | 2,850 | 29.23% | 0.67 | 39.52 | 86,790 |
| EDF | 3/3 | 3,700 | 38.46% | 1.05 | 33.37 | 240,440 |
| SF-Greedy | 3/3 | 3,640 | 37.95% | 0.89 | 33.90 | 244,340 |

## Synchronized

| Scheduler | Completed / 3 | On time | Critical on time | CPU s | mJ / scheduled packet | Peak machine load (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Cyclic | 0/3 | — | — | — | — | — |
| First-Fit | 3/3 | 10,000 | 100.00% | 1.93 | 29.89 | 199,940 |
| Next-Fit | 3/3 | 10,000 | 100.00% | 0.43 | 26.96 | 123,965 |
| EDF | 3/3 | 10,000 | 100.00% | 13.39 | 26.90 | 107,070 |
| SF-Greedy | 3/3 | 10,000 | 100.00% | 1.59 | 26.90 | 199,930 |

## Controlled channel eligibility experiment

Median count scheduled by deadline. Each competing baseline sees the entire horizon. Only the cyclic scheduler uses minor frames.

| One-channel share among second devices | Cyclic 100 ms | Cyclic 200 ms | Cyclic 500 ms | First-Fit | Next-Fit | EDF | SF-Greedy |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0% | 10,000 | 10,000 | 4,500 | 10,000 | 10,000 | 10,000 | 10,000 |
| 50% | 8,830 | 9,540 | 5,110 | 8,830 | 8,720 | 8,830 | 8,830 |
| 100% | 7,610 | 9,400 | 5,640 | 7,610 | 7,440 | 7,610 | 7,610 |
