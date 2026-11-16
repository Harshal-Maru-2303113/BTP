# LoRaWAN Domain Knowledge

## What is LoRaWAN?

LoRaWAN (Long Range Wide Area Network) is a wireless protocol for IoT devices. It uses a star-of-stars topology where many end-devices communicate with a central gateway.

### Key Physical Layer Concepts

#### Spreading Factor (SF)
- LoRa uses chirp spread spectrum with 6 spreading factors: SF7 to SF12
- Higher SF = longer range but slower data rate
- SF7: 62 ms for 10 application bytes (raw 61.696 ms, fastest)
- SF12: 1483 ms for 10 application bytes (raw 1482.752 ms, slowest, ~24× slower)
- Different SFs are quasi-orthogonal (can transmit simultaneously)

#### Channels
- EU868 band: typically 8 orthogonal carrier frequencies
- Each channel can carry one transmission at a time per SF

#### Time-on-Air (ToA)
The physical transmission duration, determined by:
- PHY payload size: application bytes + 13 bytes of LoRaWAN header (MHDR 1, DevAddr 4, FCtrl 1, FCnt 2, FPort 1, MIC 4)
- Spreading factor
- Bandwidth (125 kHz standard)
- Coding rate, preamble, CRC, header mode

Formula from Semtech SX1276 datasheet (AN1200.13, §4.1):
```
T_sym = 2^SF / BW (seconds)
T_preamble = (N_preamble + 4.25) × T_sym
N_payload = 8 + max(ceil((8L - 4·SF + 28 + CRC - 20·IH) / (4·(SF - 2·DE))) × (CR+4), 0)
ToA = (T_preamble + N_payload × T_sym) × 1000 ms
```

#### LoRaWAN Class A Energy Consumption Model
Energy across all operational transceiver and microcontroller states. The state structure follows Casals et al. (2017). The current values in `config.json` (44 mA TX, 2 µA sleep) are this project's choice, not the values Casals et al. measured on their hardware:
```
E_cycle = V · ∑ (I_state · t_state)
        = V · (I_mcu·t_mcu + I_sens·t_sens + I_tx·ToA + I_stby·t_wait1 + I_rx·t_rx1 + I_stby·t_wait2 + I_rx·t_rx2 + I_sleep·t_sleep)
```
- Transmit energy: $E_{\text{tx}} = V \cdot I_{\text{tx}} \cdot \text{ToA}$. It dominates at high SF; at SF7 the receive wait states are comparable.
- For 10 B application payload ($PL = 23\text{ B}$ with 13-byte LoRaWAN MAC overhead) at a 600 s period:
  - **SF7**: ToA = 61.696 ms, $E_{\text{cycle}} \approx 27.4\text{ mJ}$.
  - **SF12**: ToA = 1482.752 ms, $E_{\text{cycle}} \approx 233.7\text{ mJ}$ ($\approx 8.5\times$ higher!).
- Therefore, lower spreading factors save energy, at the cost of more load on those machines.

### Gateway Hardware Constraints

#### Demodulation Limit
- Gateways have a finite pool of demodulation paths. Semtech's product pages list 10 programmable parallel paths for the SX1301 (emulating 49 LoRa demodulators) and 8 + 8 LoRa demodulators for the SX1302.
- This project models a limit of **8 concurrent receptions** across all 48 logical channels. It is the `max_concurrent_demodulations` setting. FREE (arXiv:1812.05744) uses the same value.
- Exceeding the limit means extra packets are not received.

#### Non-Preemption
- Once a transmission starts on a (SF, Channel) pair, it cannot be interrupted
- No two packets can overlap on the same (SF, Channel)

### Traffic Model

#### Harmonic Periodic Traffic
- Each end-device transmits at a fixed period (e.g., every 10s, 20s, 50s, 100s)
- Periods must divide the hypercycle H to avoid boundary issues
- Within one hypercycle H = 100s, a device with period 10s generates 10 packet instances

#### Real-Time Deadlines
- Period mode (default): D = release + period
- Slack mode (stress setting): D = release + slack_factor × min_feasible_ToA
- Packets that cannot meet their deadlines are dropped, or carried over in cyclic mode
- Deadlines are clamped to H

#### Duty Cycle
- The EU868 868.0–868.6 MHz sub-band allows 1% (ETSI EN 300 220, as summarised by The Things Network)
- Enforced per device as ToA ≤ 1% of the period (`duty_cycle_limit`). So at a 10 s period, only SF7 is legal, and only up to 30 B
- Not modelled: guard times, clock drift, downlink traffic, and regional maximum payload per data rate

---

## How This Maps to the Scheduling Problem

| LoRaWAN Concept | Scheduling Concept |
|---|---|
| Packet | Job |
| (SF, Channel) pair | Machine |
| Time-on-Air | Processing time p_ij |
| Packet deadline | Job deadline D_i |
| Packet release time | Job release time r_i |
| 8-demod limit | Global resource constraint Ω(t) ≤ 8 |
| "Unrelated" machines | ToA varies by SF and payload (62 ms to 2794 ms), and duty cycle removes some pairs |

This is the **R || C_max** problem (scheduling on unrelated parallel machines), which is NP-hard. A factor of 2 is the classic polynomial-time guarantee; no polynomial algorithm beats 3/2 unless P = NP, and the gap is open. The scheduler adds release times, deadlines and the demod limit on top of it, and the factor 2 applies only to machine load.

---

## Why Packets Get Dropped

In period mode (default) all 224 packets are scheduled.

In slack mode (deadline = 1.5 × SF7 airtime) 80 are scheduled and 144 dropped:

1. **Synchronous release**: All 50 devices release at t=0, and deadlines are short (93 ms for 10 B).
2. **SF limits**: For most packets, only SF7 fits in that window.
3. **Not a proven limit**: Longer packets have longer deadlines, so a demod path can finish more than one in the window. We have no proof that no algorithm can schedule more. A simple deadline-ordered greedy reference also schedules 80, with a lower total priority (460 against 639).
