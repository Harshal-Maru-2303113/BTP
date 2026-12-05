# Real-Time Packet Scheduling in LoRaWAN

**B.Tech project by Harshal Maru (2303113), under the guidance of Professor Niraj Kumar.** The project assigns periodic uplinks to channel and spreading-factor pairs, then finds an uninterrupted interval for each admitted packet before its deadline. Several pairs share a limited number of gateway receivers.

The [project report](main.pdf) gives the model, pseudocode, proofs and experimental results. To evaluate the submission, run the default simulation below, inspect its two JSON files, then use the report replay to check the measurements in Section 8.

**Where to start**

| What would you like to check? | Where to go |
|---|---|
| Run the submitted configuration and inspect one transmission | [Installation and first run](#1-install-and-run) |
| Change a parameter or compare scheduling policies | [Scheduler commands and configuration](#2-select-a-scheduling-mode-or-change-the-workload) |
| Check a reported number against its raw data or repeat the experiment | [Reproduce Section 8](#3-reproduce-section-8-of-the-report) |
| Run a new simulation, sweep, plot or calendar export | [Experiment command reference](#4-experiment-command-reference) |
| Supply specific packet releases or trace the implementation | [Python API and source map](#5-use-explicit-packet-arrivals-or-modify-the-algorithm) |
| Check the approximation, run the tests or compile the PDF | [Verification and report build](#6-validate-changes-and-rebuild-the-report) |

## 1. Install and run

Extract the ZIP and open a terminal **inside the extracted `LoRaWAN-BTP` folder**, where `main.py` and `config.json` are together. From a repository checkout, use the repository root. The commands below use a Linux shell. On Windows, use WSL for the full workflow: the deadline benchmarks use POSIX CPU timers and fork-based multiprocessing. The project was exercised with Python 3.14 on Linux. All traffic is simulated locally. If you are starting in the directory where you saved the ZIP, use:

```bash
unzip LoRaWAN-BTP.zip
cd LoRaWAN-BTP
```

From the project root:

```bash
python3 -m venv .venv                  # Create an isolated environment for this project.
source .venv/bin/activate               # Select it for this terminal session.
python -m pip install -r requirements.txt  # Install the experiment, solver and test packages.
python main.py                          # Generate traffic, schedule it, validate it and write JSON.
```

The default simulation itself uses only the Python standard library. Install the requirements for the complete test, plotting and optional solver workflows. NumPy and Matplotlib support the studies and figures, pytest runs the tests, and PuLP is used for the optional integer-programming comparison.

**Expected first run.** The supplied configuration uses seed 42, 50 devices, a 100-second horizon, 48 channel/SF pairs and 8 shared receivers. It produces **224 scheduled packets, 0 drops, a final finish of 90,150 ms and a busiest-machine load of 2,145 ms**. The terminal also prints the validation results. Elapsed time varies by machine.

| File produced | What to inspect |
|---|---|
| `output/schedule.json` | One row per admitted packet under `schedule`, including packet and machine IDs, SF, channel, release, start, finish and deadline in ms. `dropped_packet_ids` lists the others. |
| `output/stats.json` | Start with `summary`. Then inspect receiver concurrency, per-machine load, channel utilisation, per-SF counts and energy. Cyclic runs also include frame and carryover statistics. |

For a readable summary and one actual transmission, run:

```bash
python - <<'PY'
import json
from pathlib import Path
results = Path("output")
stats = json.loads((results / "stats.json").read_text())
print(stats["summary"])
print(stats["demod_profile"])
print(json.loads((results / "schedule.json").read_text())["schedule"][0])
PY
```

For a first assessment, check that the counts in `summary` add up to 224, the receiver peak in `demod_profile` is at most its limit of 8, and the displayed packet satisfies `release_time_ms <= start_time_ms < finish_time_ms <= deadline_ms`. A receiver can be reused at the instant a transmission finishes. The automatic validator checks the complete timetable, including eligibility and overlapping intervals.

## 2. Select a scheduling mode or change the workload

| Command | What it runs |
|---|---|
| `python main.py --help` | Lists all switches. The short forms are `-c` for `--config`, `-y` for `--cyclic`, and `-v` for `--verbose`. Options can be combined, for example `python main.py -y -v`. |
| `python main.py --verbose` | The default single-horizon scheduler, with airtime, energy and bound diagnostics. |
| `python main.py --cyclic` | Admission in minor frames. With the supplied config there are ten 10-second frames. A trial is committed only when it has a complete timetable. |
| `python main.py --certify` | Prints a necessary load bound and exits before writing a schedule. For the supplied input the bound is 1,237 ms and the verdict is `UNDECIDED`; an actual timetable is needed to decide admission. |
| `python main.py --config my_case.json --ilp` | Compares single-horizon machine load with an assignment solver on the last Phase 1 packet set. Use a small workload. The comparison has a 30-second solver budget. Check `ilp_proven_optimal` before interpreting the ratio as a comparison with the optimum. |
| `python run_baseline_comparison.py` | Runs cyclic, First-Fit, Next-Fit, EDF and SF-Greedy on the same default workload. Prints a comparison and writes `output/baseline_comparison.json`. Also accepts `--config`. |

**Keep a separate configuration for new runs.** Copy `config.json` first. The example changes the receiver count, runs cyclic admission, and writes its results separately. Run from the project root; relative output paths are resolved from the working directory. Reusing an output path replaces the previous JSON there.

```bash
python - <<'PY'
import json
from pathlib import Path
cfg = json.loads(Path("config.json").read_text())
cfg["gateway"]["max_concurrent_demodulations"] = 2
cfg["traffic"]["num_end_devices"] = 12
cfg["output"]["schedule_file"] = "output/two_receivers/schedule.json"
cfg["output"]["stats_file"] = "output/two_receivers/stats.json"
Path("my_case.json").write_text(json.dumps(cfg, indent=2))
PY
python main.py --config my_case.json --cyclic
```

| Setting in the JSON | Effect and units |
|---|---|
| `network.num_channels`, `network.spreading_factors` | Define the logical machines. With eight channels and SF7 through SF12 there are 48 choices. `gateway.max_concurrent_demodulations` independently limits simultaneous receptions across them. |
| `network.hypercycle_duration_s`, `traffic.periods_s` | Horizon and candidate periods in seconds. The periodic generator uses periods that divide the horizon. At least one must divide it and be eligible for the generated payload. |
| `traffic.num_end_devices`, `traffic.payload_sizes_bytes`, `traffic.priority_range`, `traffic.seed` | Control the generated population. Higher priority values indicate more important packets. Retain the seed for paired comparisons. |
| `cyclic_executive.deadline_mode` | `period` makes the deadline one period after release. `slack` uses `traffic.deadline_slack_factor` times the fastest modeled airtime, capped by the period and horizon. The deadline mode also applies to traffic generated for a single-horizon run. |
| `cyclic_executive.minor_cycle_duration_s`, `minor_cycle_durations_s` | A uniform frame length must divide the horizon. For unequal frames, set the second field to positive lengths summing to the horizon. `enable_packet_carryover` and `max_carryover_cycles` control deferral within the original deadline. |
| `toa_mode`, `lora_phy`, `network.duty_cycle_limit` | `real` uses the LoRa airtime formula; `synthetic` uses the simplified model. PHY settings include bandwidth in Hz, coding rate and preamble length. A duty-cycle limit of 0.01 allows airtime up to 1% of the device period for a packet-machine choice. |
| `energy.enable_energy_optimization`, `validation.check_invariants` | Toggle energy-aware moves and independent timetable checks. Keep validation enabled when comparing policies or testing changes. |

For all fields and output definitions, see the [input guide](input.md) and [output guide](output.md).

## 3. Reproduce Section 8 of the report

Use the supplied `config.json`. The replay calls the same workload generator, schedulers, validators and frame experiment used for the report and compares results against the two submitted CSV files. Run the short check first.

```bash
python reproduce_report.py
python reproduce_report.py --full --workers 4
```

Both commands print their checks to the terminal and leave the reference CSVs in place. The first command checks three scheduling policies on 1,000 grouped-alarm packets and four interference levels, all with seed 17. The full command checks **60 scheduling runs and 20 frame runs**. It prints a matched row count for each CSV and exits with an error if a measurement differs. CPU and wall time are recorded host measurements and are excluded from equality checks. If memory is limited, set `--workers 1`. The large workloads take longer, and each individual scheduling call has a 180 CPU-second budget.

| Report output | Inputs and expected comparison |
|---|---|
| Section 8.2, Figure 1 | Grouped alarms, five offered sizes from 1,000 to 50,000 packets, population seeds 17, 42 and 73. The plotted value is the median of each run's `100 * critical / critical_offered`. At 50,000 packets the medians are 10.69% for EDF, 47.09% for priority-tied EDF and 46.80% for cyclic admission. |
| Section 8.3, Table 1 | Large-payload bursts, 50,000 offered packets, the same three seeds and five policies. The median cyclic result is 3,890 admitted and 181.10 s busiest-machine load. EDF gives 3,830 admitted and 247.79 s. Compare admissions alongside energy and CPU cost. |
| Section 8.4, Table 2 | 100 devices, eight receivers, 100 frames, five seeds and four interference fractions. At 20% interference, median delivery is 76.97% of releases on the first attempt and 88.85% including retries. |

Raw records are in [scheduling measurements](output/report_experiment_results.csv) and [interference measurements](output/report_interference_results.csv). Each row represents one policy/workload/seed or one interference/seed pair. For the report, calculate each metric within a run, then take the median over the designated seeds. Two further CSVs in the submission, `professor_retry_energy.csv` and `professor_hyperperiod.csv`, are inputs used by the regression tests.

**Check a table value directly from the submitted CSV.** This example reconstructs the cyclic row's admission count and peak load in Table 1. It works with the Python standard library, even before installing the experiment dependencies.

```bash
python - <<'PYDATA'
import csv
from statistics import median
with open("output/report_experiment_results.csv", newline="") as source:
    trials = [r for r in csv.DictReader(source)
              if r["scenario"] == "large_payload" and r["offered"] == "50000"
              and r["algorithm"] == "Cyclic"]
assert {int(r["seed"]) for r in trials} == {17, 42, 73} and len(trials) == 3
print("Median packets admitted:", median(int(r["scheduled"]) for r in trials))
print("Median peak load (s):", median(int(r["max_machine_load_ms"]) for r in trials) / 1000)
PYDATA
```

**How to read the metrics.** `machine_makespan_ms` is the maximum total airtime assigned to any one channel/SF pair; `makespan_ms` is the last finish on the calendar. In cyclic mode, `peak_frame_machine_load_ms` measures the largest load inside a *single* frame. The factor-two theorem concerns fixed-set machine load. Deadline and receiver feasibility come from checking the actual intervals. `feasible: false` can accompany a valid timetable for the admitted subset when some offered packets were dropped. Admission counts scheduled attempts; the separate interference model counts delivered packets. Scheduling energy is modeled in mJ for admitted packets. The frame study reports radio energy in J and J per delivery.

## 4. Experiment command reference

Run commands in this section from the project root with the environment active. For an option-taking program, append `--help` to print its syntax, for example `python professor_baseline.py --help`. The fixed sweeps listed below start running as soon as they are invoked. For plots on a machine without a display, use `export MPLBACKEND=Agg`.

### Run one slotted frame study

The frame simulator writes JSON to standard output. This command saves the individual transmissions, failed first attempts, successful retries, expirations and energy totals for one case.

```bash
python professor_baseline.py --nodes 100 --receivers 8 --seed 17 --fault-seed 17 \
  --alpha 0.2 --frames 100 --retx-seconds 5 > output/frame-case.json
```

Here a frame lasts 100 seconds. `--alpha` sets the fraction of first-attempt time affected by interference across all pairs; `--retx-seconds` selects 0, 5, 10 or 15 seconds. Zero selects the no-ACK/no-retry control with the default ACK setting. To inspect the exact release count and horizon first, use `--describe-workload`. For a tractable full-cycle study, use `--period-grid five-period --full-hyperperiod`. The unrestricted period grid can have a very large least common multiple.

| Frame option | Meaning and default |
|---|---|
| `--nodes 100`, `--receivers 8` | Select the device population and simultaneous receiver limit. The default values are shown. |
| `--seed 42`, `--fault-seed 42` | Set the population seed and the independent interference seed. Keep both fixed when comparing two receiver or retry settings. |
| `--rho 0` | Changes minimum SF by one step for a fraction of the population, with clipping at SF7 and SF12. The sign sets the direction and the absolute value sets the probability. Range −1 to 1; zero gives the baseline population. |
| `--frames 1`, `--full-hyperperiod` | Simulate one or more 100-second frames, or choose the entire release-pattern cycle. Select one horizon option per invocation. |
| `--period-grid unrestricted`, `--period-grid five-period` | Draw legal integer periods up to 1,000 s, or draw from 100, 200, 400, 500 and 1,000 s. |
| `--alpha 0`, `--retx-seconds 5`, `--ack-seconds 2` | Set interference fraction (0–1), retry duration (0, 5, 10 or 15 s), and optional ACK duration. ACK time normally follows the population bitmap. With retries disabled, let the program set ACK time to zero. |

```bash
# Inspect the release count and horizon before allocating a full timetable.
python professor_baseline.py --nodes 100 --seed 17 --period-grid five-period --describe-workload

# Run that complete cycle and save the output as a separate file.
python professor_baseline.py --nodes 100 --seed 17 --period-grid five-period --full-hyperperiod > output/full-cycle.json
```

With seed 17, the five-period example above reports a 2,000-second hyperperiod, 20 frames and 656 releases. In `frame-case.json`, check `released = scheduled + missed + pending_at_end` and `delivered = first_attempt_delivered + retry_delivered`. A packet pending at the observation boundary still has time before its deadline. Use `observation_s` and `hyperperiod_s` to see exactly how much of the release cycle was observed.

### Deadline benchmarks and plots

Each command below can be run as written. The default results directory is `output/`. The package ships the report measurements; the wider suites create their own datasets. The benchmark accepts `--suite` (default `traffic`), `--workers` (default 4), `--budget` (default 45 CPU seconds **per scheduler call**) and `--output PATH` for a separate CSV. The commands use 180 CPU seconds for the report-scale workloads. A suite can take considerably more wall time than one call's budget.

| Command | Question answered | File created under `output/` |
|---|---|---|
| `python benchmark_deadline_stress.py --suite traffic` | How do the five policies behave on staggered, weak-link, grouped-alarm, large-payload and synchronized traffic? | `deadline_stress_10k.csv` |
| `python benchmark_deadline_stress.py --suite pairs` | What changes when one member of a device pair can use only one channel? Tests restriction probabilities of 0%, 50% and 100%. | `deadline_channel_pairs_10k.csv` |
| `python benchmark_deadline_stress.py --suite frames` | How does cyclic admission on the paired workloads change with 200 or 500 ms frames? | `deadline_frame_sweep_10k.csv` |
| `python benchmark_deadline_stress.py --suite extended --budget 180` | Give the cyclic scheduler a longer CPU budget on the staggered 10,000-packet case. | `deadline_extended_10k.csv` |
| `python summarize_deadline_stress.py` | After the four commands above, summarize their per-seed results using the default CSV names. | `deadline_stress_tables.md` and `deadline_stress_10k.png` |
| `python benchmark_deadline_stress.py --suite scaling --workers 4 --budget 180` | Compare cyclic with four baselines on both workloads at five sizes from 1,000 to 50,000 packets. | `deadline_packet_scaling.csv` |
| `python plot_packet_scaling.py` | Plot the completed scaling suite, including admission, energy, both makespans and CPU time. | `packet_scaling/large_packet_comparison.pdf` and seven PNGs |
| `python benchmark_deadline_stress.py --suite priority --workers 4 --budget 180` | Compare EDF, priority-tied EDF and cyclic on the same populations. | `deadline_priority_control.csv` |
| `python plot_packet_scaling.py --priority-control` | Plot the priority suite's critical and total admissions. | `packet_scaling/priority_control.png` |
| `python plot_deadline_evaluations.py` | Run the period- and slack-deadline dashboard workloads and draw their comparisons. | `dashboard/deadline_evaluation_results.json` and six PNG figures |

For **assignment alone**, the following pair generates a small checkpoint and then plots it. Increase `--sizes` or `--runs` to extend the study. Here `--runs` (`-r`) is repetitions per size, `--workers` (`-w`) controls parallelism, `--seed` selects the base seed, and `--out` (`-o`) names the checkpoint. The plotter accepts `--json` (`-j`) and `--outdir` (`-o`).

```bash
python simulate_scaling.py --sizes 10 50 --runs 2 --workers 1 --seed 2026 --out output/assignment-small.json
python plot_scaling_results.py --json output/assignment-small.json --outdir output/assignment-small
```

Read `output/assignment-small/simulation_dashboard.png` alongside its JSON. It compares machine load, load divided by a lower bound, and assignment runtime. The gap to a lower bound can exceed the gap to the true optimum.

### Slotted delivery, energy and calendar studies

The fixed sweep commands below write CSVs into `output/` and create PNG summaries where indicated. Running a sweep again replaces its default results. Use a second extracted copy for new studies if you want to keep the bundled regression fixtures alongside your original measurements.

| Command | What it varies or reads | Main output in `output/` |
|---|---|---|
| `python benchmark_professor_nodes.py` | Sweeps 100, 200, 300, 400 and 500 devices. | `professor_node_sweep.csv` and PNG |
| `python benchmark_professor_rho.py` | Shifts minimum SF using five values of rho on paired populations. | `professor_rho_sweep.csv` and PNG |
| `python benchmark_professor_concurrency.py` | Runs identical traffic and faults with 1, 2, 4 and 8 receivers. | `professor_concurrency.csv` and PNG |
| `python benchmark_professor_faults.py` | Holds first-attempt schedules fixed while varying interference across four levels. | `professor_fault_sweep.csv` and PNG |
| `python benchmark_professor_energy.py` | Compares zero ACK/retries with 5-, 10- and 15-second retry windows using modeled radio energy. | `professor_retry_energy.csv`, `professor_retry_energy_paired.csv` and PNG |
| `python benchmark_professor_energy.py --summarize-existing` | Reads the existing raw energy CSV and recomputes the within-seed differences between the 0 s and 5 s configurations. Works with the bundled fixture. | `professor_retry_energy_paired.csv` |

**Hyperperiods and calendar exports.** These commands depend on one another. The submission includes `professor_hyperperiod.csv`, so the first summary can also be run immediately on the supplied data.

| Command | Input and purpose | Output in `output/` |
|---|---|---|
| `python benchmark_professor_hyperperiod.py` | Generates the full-grid and unrestricted observation cases. To keep a fresh checkpoint separately, use `--output output/my-periods.csv`. To continue that run, use `--output output/my-periods.csv --resume` with the same implementation and configuration. | `professor_hyperperiod.csv` by default |
| `python summarize_professor_hyperperiod.py` | Groups the default hyperperiod CSV by load band. | `professor_hyperperiod_bands.csv` and `professor_hyperperiod.png` |
| `python summarize_professor_utilization.py` | Combines the node-sweep CSV and the default hyperperiod CSV by offered utilisation. | `professor_utilization_bands.csv` |
| `python summarize_professor_unrestricted.py` | Uses those same two CSVs to reconstruct the unrestricted-period case list and observation horizons. | `professor_unrestricted_cases.csv` |
| `python benchmark_professor_calendars.py --placements output/placements.csv` | Reads the default hyperperiod and unrestricted-case CSVs, constructs first-attempt calendars, and checks each placement. | `professor_first_attempt_calendars.csv` plus `placements.csv` |

The calendar exporter also accepts `--results-dir DIR` for the two input CSVs and `--summary PATH` for its summary. Omit `--placements` to generate only the summary. Run the node sweep before the two commands that combine populations.

## 5. Use explicit packet arrivals or modify the algorithm

To supply a trace, construct one `Packet` per release. Times passed to the Python API are integer **milliseconds**; each deadline is absolute. Give the full workload unique packet IDs from zero through `n-1`. Matrices use packet IDs for rows and machine IDs for columns. For example, run this from the project root:

```bash
python - <<'PY'
from config_loader import load_config
from data_structures import Packet
from packet_generator import create_machines
from lorawan_toa import compute_toa_matrix
from lorawan_energy import compute_energy_matrix
from scheduler.lorawan_scheduler import lorawan_hypercycle_scheduler

cfg = load_config()
machines = create_machines(cfg)
packets = [
    Packet(id=0, release_time=0, deadline=200, priority=10, payload_size=10, device_id=0, period=10000),
    Packet(id=1, release_time=30, deadline=240, priority=1, payload_size=20, device_id=1, period=10000),
]
airtimes = compute_toa_matrix(packets, machines, cfg)
energies = compute_energy_matrix(packets, machines, cfg, airtimes)
plan = lorawan_hypercycle_scheduler(packets, machines, airtimes, H_ms=1000,
                                    max_demod=2, E_full=energies, check_invariants=True)
for entry in plan.entries:
    print(entry.packet_id, entry.machine_id, entry.start_time, entry.finish_time)
print("Dropped:", plan.dropped_packet_ids)
PY
```

| Where to look | Responsible files |
|---|---|
| Inputs and units | `config_loader.py`, `data_structures.py`, `packet_generator.py`, `lorawan_toa.py`, `lorawan_energy.py` |
| Load approximation and proof | `approximation/binary_search.py`, `truemper.py`, `blocking_flow.py` and `graph_utils.py` in the same directory; [proof notes](upper_bound_proof.md) |
| Energy moves, EDF placement, receiver checks, admission | `scheduler/energy_optimizer.py`, `scheduler/lorawan_scheduler.py`, `segment_tree.py`, `scheduler/cyclic_hypercycle_wrapper.py` |
| Comparison policies and delivery model | `baselines.py`, `benchmark_deadline_stress.py`, `professor_baseline.py` |
| Independent checks and results | `validator/`, `tests/`, `stats.py`, `output_writer.py` |

## 6. Validate changes and rebuild the report

```bash
python -m pytest -q
python -m pytest -q tests/test_scheduler.py tests/test_deadline_baselines.py
```

The first command runs the full suite. The second focuses on the scheduler and baseline policies. The suite exercises deadlines, receiver limits, carryover, lower bounds, energy, frame accounting and experiment integrity. For `--ilp`, a PuLP-compatible solver enables the integer program. With no available backend, the project uses its built-in branch-and-bound search. A time-limited incumbent is reported separately from a proven optimum.

### Check a particular claim

| Command | Evidence to look for |
|---|---|
| `python -m pytest -q tests/test_scheduler.py::test_default_benchmark_exact_machine_load_certificate` | Checks the counting obstruction below 1,238 ms and an assignment achieving 1,238 ms on the default 224-packet instance. Compare the 2,145 ms observed load to this assignment optimum. |
| `python -m pytest -q tests/test_scheduler.py::test_admission_certificate_requires_a_schedule` | Exercises the example where the scalar load check passes but the packets cannot all meet their deadline. |
| `python -m pytest -q tests/test_scheduler.py::test_phase2_repair_moves_packet_and_keeps_bound` | Checks that a packet can change machines during deadline repair while the load bound is preserved. |
| `python -m validator.feasibility_certificate` | Reads `config.json` and prints the load lower bound, horizon, verdict and modeled minimum energy. Writes its result to the terminal. |
| `python -m validator.bruteforce_comparator` | Checks the exact search on small instances, compares assignments on several sizes, then examines the admitted set in the saved schedule. First run `python main.py` with the same config. Read the proof-status column when a search reaches its time limit. |

### Rebuild the report

To rebuild [the PDF](main.pdf) from [the LaTeX source](main.tex), install a TeX distribution with pdfLaTeX, latexmk, PGFPlots, Latin Modern, amsthm and the packages listed in the preamble, then run:

```bash
mkdir -p build
latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir=build main.tex
```

Open `build/main.pdf`. The figure coordinates and result tables are embedded in the TeX source. After changing an experiment, update its summary values in the source before rebuilding.

### Diagnosing an unexpected result

| Symptom | What to check |
|---|---|
| A command cannot find `config.json`, a CSV, or an imported project module | Start in the extracted folder containing `README.md`. For validators, use the exact `python -m` commands in the verification table. Some plotters first require the matching experiment CSV at its default path. |
| A package import fails | Activate `.venv`, then run `python -m pip check` to check the installed dependencies. `python -m pip --version` shows which environment receives installations. |
| A changed receiver count seems to have no effect | `main.py --config my_case.json` and `run_baseline_comparison.py --config my_case.json` use your chosen config. The named deadline suites set their own channel, receiver, frame and population values for the published scenarios. For the slotted frame CLI use `--receivers`. |
| A cyclic workload is rejected during configuration | For uniform frames the horizon must be divisible by the frame length. For unequal frames, check that every duration is positive and that the sum equals the horizon. Also check that at least one traffic period divides the horizon. |
| A run drops packets despite a low busiest-machine load | Inspect `dropped_packets_detail` in the stats, along with releases, deadlines, receiver occupancy and frame boundaries. In cyclic runs, `per_cycle_summary` and `recovered_packet_ids` show how deferral affected service. |
| A benchmark row says `timeout`, or the replay differs | A timeout exhausts that policy's per-call CPU budget. The raw benchmark accepts `--budget`. For the published replay, restore the supplied config and reference CSVs, and use `--workers 1` if memory is constrained. Timing varies across hosts. |
