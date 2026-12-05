# Input Specification & Configuration Guide

This document describes all inputs, configuration options, data structures, and physical parameters used by the **LoRaWAN Hypercycle Scheduler**.

---

## Table of Contents
1. [Command-Line Interface (CLI)](#1-command-line-interface-cli)
2. [Configuration File (`config.json`)](#2-configuration-file-configjson)
3. [Gateway Machine Model](#3-gateway-machine-model)
4. [Traffic and Packet Generation Model](#4-traffic-and-packet-generation-model)
5. [Physical Time-on-Air (ToA) Matrix Calculation](#5-physical-time-on-air-toa-matrix-calculation)
6. [Input Validation and Invariants](#6-input-validation-and-invariants)

---

## 1. Command-Line Interface (CLI)

The simulation is executed via `main.py`. It accepts the following command-line flags:

```bash
python main.py [OPTIONS]
```

### Supported Arguments

| Flag | Long Option | Type | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `-c` | `--config` | `string` | `config.json` | Path to the JSON configuration file. |
| `-y` | `--cyclic` | `flag` | `False` | Enable cyclic executive mode. |
| | `--certify` | `flag` | `False` | Print the proven lower bound on OPT against H and exit without scheduling. |
| | `--ilp` | `flag` | `False` | Run the ILP solver (PuLP, or Branch-and-Bound if no solver) to benchmark the 2-approximation makespan. Reports whether optimality was proven. |
| `-v` | `--verbose` | `flag` | `False` | Enable verbose diagnostic logging (per-SF ToA values, detailed progress). |

### Example Invocations

```bash
# Standard run using default config.json
python main.py

# Run with custom configuration
python main.py --config configs/heavy_traffic.json

# Run with exact optimum benchmarking and verbose logging
python main.py --ilp --verbose
```

---

## 2. Configuration File (`config.json`)

The entire simulation is parameterized through `config.json`. Below is the complete schema breakdown:

### Complete Annotated Example

```json
{
    "network": {
        "num_channels": 8,
        "spreading_factors": [7, 8, 9, 10, 11, 12],
        "hypercycle_duration_s": 100,
        "duty_cycle_limit": 0.01
    },
    "gateway": {
        "max_concurrent_demodulations": 8
    },
    "traffic": {
        "num_end_devices": 50,
        "payload_sizes_bytes": [10, 20, 30, 50],
        "periods_s": [10, 20, 50, 100],
        "priority_range": [1, 10],
        "seed": 42,
        "deadline_slack_factor": 1.5
    },
    "lora_phy": {
        "bandwidth_hz": 125000,
        "coding_rate": 1,
        "preamble_symbols": 8,
        "crc_enabled": true,
        "explicit_header": true,
        "low_data_rate_optimize": "auto"
    },
    "toa_mode": "real",
    "validation": {
        "run_ilp_comparison": false,
        "check_invariants": true
    },
    "output": {
        "schedule_file": "output/schedule.json",
        "stats_file": "output/stats.json"
    },
    "energy": { "...": "see repo_docs/06_CONFIGURATION_REFERENCE.md" },
    "cyclic_executive": {
        "...": "see repo_docs/06_CONFIGURATION_REFERENCE.md",
        "deadline_mode": "period"
    }
}
```

### Detailed Field Descriptions

#### `network`
* **`num_channels`** (`int`, default: `8`):
  Number of orthogonal carrier frequency channels (N_ch).
* **`spreading_factors`** (`List[int]`, default: `[7, 8, 9, 10, 11, 12]`):
  List of supported spreading factors (N_sf). LoRa supports SF7 through SF12.
* **`hypercycle_duration_s`** (`int` or `float`, default: `100`):
  Duration of the scheduling hypercycle H in seconds. Converted internally to integer milliseconds (H_ms = H × 1000 = 100,000 ms).
* **`duty_cycle_limit`** (`float` or `null`, default in `config.json`: `0.01`):
  Largest allowed ToA / period per device. A machine that breaks it gets `p_ij = INF`. A device whose payload breaks it at its sampled period, even at the fastest SF, uses the next legal period. `null` disables the rule. The 1% value applies to the EU868 868.0–868.6 MHz sub-band.

#### `gateway`
* **`max_concurrent_demodulations`** (`int`, default: `8`):
  Maximum number of simultaneous packet receptions (N_demod_max) across all channels. This is a modelling choice: Semtech lists 10 programmable parallel paths for the SX1301 (8 of them multi-SF LoRa) and more demodulators for the SX1302.

#### `traffic`
* **`num_end_devices`** (`int`, default: `50`):
  Number of active end-devices communicating with the gateway.
* **`payload_sizes_bytes`** (`List[int]`, default: `[10, 20, 30, 50]`):
  List of allowable application payload sizes in bytes. Devices sample uniformly from this set.
* **`periods_s`** (`List[int]`, default: `[10, 20, 50, 100]`):
  Allowable periodic transmission intervals in seconds. The generator retains only periods that divide the configured horizon H.
* **`priority_range`** (`[float, float]`, default: `[1, 10]`):
  Interval [Π_min, Π_max] from which device priorities are uniformly sampled. Higher numbers denote higher priority.
* **`seed`** (`int`, default: `42`):
  RNG seed for deterministic, reproducible traffic generation.
* **`deadline_slack_factor`** (`float`, default: `1.5`):
  Multiplier used only when `cyclic_executive.deadline_mode` is `"slack"`:
  `Deadline = r_i + floor(1.5 × min_j(p_ij))`. The default `"period"` mode uses `Deadline = r_i + T_i`.

#### `lora_phy` (LoRa Physical Layer)
* **`bandwidth_hz`** (`int`, default: `125000`):
  Channel bandwidth BW in Hertz (125 kHz standard uplink).
* **`coding_rate`** (`int`, default: `1`):
  Error correction coding rate indicator:
  * `1`: CR 4/5
  * `2`: CR 4/6
  * `3`: CR 4/7
  * `4`: CR 4/8
* **`preamble_symbols`** (`int`, default: `8`):
  Number of unmodulated preamble symbols N_preamble (standard LoRa preamble is 8 symbols).
* **`crc_enabled`** (`bool`, default: `true`):
  Whether the 16-bit payload CRC is appended.
* **`explicit_header`** (`bool`, default: `true`):
  Whether explicit header mode is enabled (`IH = 0`).
* **`low_data_rate_optimize`** (`string`, default: `"auto"`):
  Low Data Rate Optimization (LDRO):
  * `"auto"`: Automatically enabled when symbol duration T_sym > 16 ms (SF11 and SF12 at 125 kHz BW).
  * `"on"` / `"off"`: Explicitly force enabled/disabled.

#### `toa_mode`
* **`toa_mode`** (`string`, default: `"real"`):
  * `"real"`: Calculates airtime using the Semtech SX1276 equations, with the 13-byte LoRaWAN header added to the payload.
  * `"synthetic"`: ToA = 50 × 2^(SF-7) ms, for testing.

#### `validation`
* **`run_ilp_comparison`** (`bool`, default: `false`):
  If `true`, runs the ILP solver on the packets of the last Phase 1 run. Not available in cyclic mode.
* **`check_invariants`** (`bool`, default: `true`):
  If `true`, validates non-preemption, release and deadline compliance, single scheduling of each packet, and peak demodulation after scheduling. `main.py` exits with code 1 and writes no output if this fails.

#### `output`
* **`schedule_file`** (`string`, default: `"output/schedule.json"`): Output path for the detailed packet schedule.
* **`stats_file`** (`string`, default: `"output/stats.json"`): Output path for simulation statistics.

---

## 3. Gateway Machine Model

The gateway physical receiver is modeled as an array of m unrelated parallel machines:
```
m = N_ch × N_sf = 8 × 6 = 48 machines
```

### Machine Indexing Scheme
Machines are indexed in **channel-major order**:
```
Machine ID j = channel × N_sf + (SF - 7)
```

| Machine ID | Channel | Spreading Factor | Label |
| :---: | :---: | :---: | :---: |
| `0` | `0` | SF7 | `SF7_CH0` |
| `1` | `0` | SF8 | `SF8_CH0` |
| `2` | `0` | SF9 | `SF9_CH0` |
| `3` | `0` | SF10 | `SF10_CH0` |
| `4` | `0` | SF11 | `SF11_CH0` |
| `5` | `0` | SF12 | `SF12_CH0` |
| `6` | `1` | SF7 | `SF7_CH1` |
| `...` | `...` | `...` | `...` |
| `47` | `7` | SF12 | `SF12_CH7` |

Each machine M_j operates as an independent, non-preemptive communication resource. Transmissions assigned to the same machine M_j cannot overlap in time.

---

## 4. Traffic and Packet Generation Model

### End-Device Profile
For each device d in {0, ..., N_dev - 1}, the generator samples:
1. **Period** T_d: Sampled uniformly from `periods_s` (filtered to divisors of H), then raised to the next legal period if the duty-cycle limit requires it.
2. **Payload Size** L_d: Sampled uniformly from `payload_sizes_bytes`.
3. **Priority** Π_d: Sampled uniformly from `[priority_range[0], priority_range[1]]`.

### Packet Instance Expansion
Because traffic is periodic, each device d emits packets at regular intervals T_d across [0, H):
```
K_d = H / T_d  (packet instances)
```

For the k-th instance (k = 0, 1, ..., K_d - 1):
* **Release Time (r_i):**
  `r_i = k · T_d × 1000 ms`
* **Absolute Deadline (D_i):**
  `D_i = r_i + T_d` in period mode; `D_i = min(r_i + floor(slack_factor × min_j(p_ij)), r_i + T_d, H_ms)` in slack mode.
* **Priority (Π_i):** Inherited from parent device.
* **Payload (L_i):** Inherited from parent device.

### Default Traffic Workload Summary
With 50 end-devices, seed 42, H = 100 s, the 1% duty cycle, and periods {10, 20, 50, 100} s:
* 10s period: generates 10 instances per device
* 20s period: generates 5 instances per device
* 50s period: generates 2 instances per device
* 100s period: generates 1 instance per device
* **Total generated packets:** n = 224 packets (234 with `duty_cycle_limit: null`).

---

## 5. Physical Time-on-Air (ToA) Matrix Calculation

When `toa_mode = "real"`, processing times p_ij are derived from the Semtech SX1276 LoRa physical layer specifications:

### Symbol Duration
```
T_sym = 2^SF / BW  (seconds)
```

### Preamble Duration
```
T_preamble = (N_preamble + 4.25) × T_sym
```

### Payload Symbol Count
```
N_payload = 8 + max(ceil((8 · L_i - 4 · SF + 28 + CRC - 20 · IH) / (4 · (SF - 2 · DE))) · (CR + 4), 0)
```
where:
* `L_i` is the PHY payload: application bytes + 13 bytes of LoRaWAN header
* `CRC = 16` (if `crc_enabled`), else `0`
* `IH = 0` (explicit header enabled)
* `CR = 1` (coding rate 4/5)
* `DE = 1` if `T_sym > 16 ms` (Low Data Rate Optimization), else `0`

### Total Airtime Matrix Entry (p_ij)
```
p_ij = ceil((T_preamble + N_payload × T_sym) × 1000) ms
```

If `p_ij` breaks the duty-cycle limit for the packet's period, `p_ij = INF` (represented as `10**18`). Deadlines do not set INF; Phase 2 handles them.

### Representative Time-on-Air Values (125 kHz Bandwidth, CR 4/5)

| SF | T_sym | 10 B | 20 B | 30 B | 50 B |
|:---:|:---:|:---:|:---:|:---:|:---:|
| SF7 | 1.024 ms | 62 ms | 72 ms | 88 ms | 119 ms |
| SF8 | 2.048 ms | 114 ms | 134 ms | 165 ms | 216 ms |
| SF9 | 4.096 ms | 206 ms | 247 ms | 288 ms | 391 ms |
| SF10 | 8.192 ms | 371 ms | 453 ms | 535 ms | 699 ms |
| SF11 | 16.384 ms | 824 ms | 988 ms | 1151 ms | 1479 ms |
| SF12 | 32.768 ms | 1483 ms | 1811 ms | 2139 ms | 2794 ms |

Columns are application payload sizes. Values are integer ms after rounding up.

---

## 6. Input Validation and Invariants

Before execution, the configuration and generated data must satisfy:

1. **Eligible period filter:**
   `For each retained T_k:  (H_ms % (T_k × 1000)) == 0`
   Periods that do not divide H are ignored. If none is left, generation raises `ValueError`.
2. **Release and Deadline Invariant:**
   `For all i:  0 ≤ r_i < D_i ≤ H_ms`
3. **Hardware Capacity Invariant:**
   `N_ch ≥ 1,  N_demod_max ≥ 1,  N_sf ≥ 1`
4. **Usable Machine Rule:**
   A packet with no finite `p_ij` is dropped before Phase 1. The generator does not emit such packets.
