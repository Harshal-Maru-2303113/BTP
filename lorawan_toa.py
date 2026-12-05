"""LoRaWAN Time-on-Air (ToA) computation.

Implements the Semtech SX1276 ToA formula exactly as described in the
datasheet (AN1200.13) and adds a synthetic mode for algorithmic testing.

Reference
---------
Semtech, "LoRa Modem Designer's Guide", AN1200.13, §4.1.
"""

import math
from functools import lru_cache

from config_loader import SimConfig
from data_structures import INF, Machine, Packet, packets_in_id_order

LOW_DATA_RATE_THRESHOLD_MS = 16.0


def compute_phy_payload_len(app_payload_bytes: int, fopts_bytes: int = 0) -> int:
    """LoRaWAN PHY payload length: MHDR 1 + DevAddr 4 + FCtrl 1 + FCnt 2 + MIC 4 = 12,.

    plus FOpts, plus FPort 1 and the application bytes when there are any.
    """
    if app_payload_bytes > 0:
        return 12 + fopts_bytes + 1 + app_payload_bytes
    return 12 + fopts_bytes


def _should_enable_low_data_rate(sf: int, bw_hz: int, mode: str) -> bool:
    """Low data rate optimisation is mandatory when symbol duration > 16 ms."""
    if mode == "on":
        return True
    if mode == "off":
        return False
    # "auto": enable when T_sym > 16 ms
    t_sym_ms = (2**sf / bw_hz) * 1000
    return t_sym_ms > LOW_DATA_RATE_THRESHOLD_MS


def compute_toa_ms(
    payload_bytes: int,
    sf: int,
    bw_hz: int,
    coding_rate: int = 1,
    preamble_symbols: int = 8,
    crc_enabled: bool = True,
    explicit_header: bool = True,
    ldr_mode: str = "auto",
) -> float:
    """Compute the Time-on-Air in **milliseconds** for a single LoRa packet.

    Parameters
    ----------
    payload_bytes : int
        PHY payload size in bytes (use compute_phy_payload_len for app data).
    sf : int
        Spreading factor (7–12).
    bw_hz : int
        Bandwidth in Hz (typically 125000).
    coding_rate : int
        Coding rate denominator offset: CR = 4/(4+coding_rate).
        1 → 4/5,  2 → 4/6,  3 → 4/7,  4 → 4/8.
    preamble_symbols : int
        Number of programmed preamble symbols.
    crc_enabled : bool
        Whether the CRC field is appended.
    explicit_header : bool
        Explicit header mode (True) vs implicit (False).
    ldr_mode : str
        Low data rate optimise: "auto" | "on" | "off".

    Returns
    -------
    float
        Transmission duration in milliseconds.

    """
    # Symbol duration
    t_sym = (2**sf) / bw_hz  # seconds

    # Preamble duration (datasheet: n_preamble + 4.25 symbols)
    t_preamble = (preamble_symbols + 4.25) * t_sym

    # Payload symbol count
    de = 1 if _should_enable_low_data_rate(sf, bw_hz, ldr_mode) else 0
    ih = 0 if explicit_header else 1
    crc_bits = 16 if crc_enabled else 0

    numerator = 8 * payload_bytes - 4 * sf + 28 + crc_bits - 20 * ih
    denominator = 4 * (sf - 2 * de)

    if denominator <= 0:
        # Degenerate case – shouldn't happen for SF >= 7
        n_payload = 8
    else:
        n_payload = 8 + max(math.ceil(numerator / denominator) * (coding_rate + 4), 0)

    t_payload = n_payload * t_sym
    toa_s = t_preamble + t_payload
    return toa_s * 1000.0  # → milliseconds


def packet_toa_ms(app_payload_bytes: int, sf: int, config: SimConfig) -> int:
    """Integer airtime (ms) of one LoRaWAN uplink, including the MAC header."""
    phy = config.lora_phy
    if config.toa_mode == "real":
        raw = compute_toa_ms(
            payload_bytes=compute_phy_payload_len(app_payload_bytes),
            sf=sf,
            bw_hz=phy.bandwidth_hz,
            coding_rate=phy.coding_rate,
            preamble_symbols=phy.preamble_symbols,
            crc_enabled=phy.crc_enabled,
            explicit_header=phy.explicit_header,
            ldr_mode=phy.low_data_rate_optimize,
        )
    else:
        # Synthetic mode: ToA proportional to 2^SF
        raw = (2**sf) / (2**7) * 50.0  # SF7 -> 50 ms baseline
    return max(1, math.ceil(raw))  # at least 1 ms


def compute_toa_matrix(
    packets: list[Packet], machines: list[Machine], config: SimConfig,
) -> list[list[int]]:
    """Build the n x m Time-on-Air matrix P.

    Rows are indexed by packet ID. Construct from the full dense ID set 0..n-1
    in any order and reuse the matrix for sparse subsets.
    P[i][j] = integer ToA in ms for packet i on machine j, or INF if machine j
    would break the device duty-cycle limit (ToA > limit * period).
    """
    limit = config.network.duty_cycle_limit
    toa_cache: dict = {}  # (payload, sf) -> ToA
    airtimes = [[INF] * len(machines) for _ in packets]

    for i, pkt in enumerate(packets_in_id_order(packets)):
        for j, mach in enumerate(machines):
            key = (pkt.payload_size, mach.sf)
            if key not in toa_cache:
                toa_cache[key] = packet_toa_ms(pkt.payload_size, mach.sf, config)
            if limit is None or toa_cache[key] <= limit * pkt.period:
                airtimes[i][j] = toa_cache[key]

    return airtimes


@lru_cache(maxsize=8192)
def _rounded_exponent(p: int, m: int) -> int:
    # Estimate in floating point, then verify both inequalities in integer arithmetic.
    c = int(math.log(p) / math.log1p(1 / m))
    while (m + 1) ** c > p * m**c:
        c -= 1
    while (m + 1) ** (c + 1) <= p * m ** (c + 1):
        c += 1
    return c


def compute_cost_matrix(P: list[list[int]], m: int) -> list[list[int]]:
    """Build the cost matrix C using Truemper's logarithmic transformation.

    C[i][j] = floor(log_b(P[i][j]))  where  b = 1 + 1/m.

    For infeasible entries (P[i][j] == INF), C[i][j] = INF.
    """
    n = len(P)

    costs = [[INF] * m for _ in range(n)]

    for i in range(n):
        for j in range(m):
            p = P[i][j]
            if p >= INF:
                continue
            if p <= 0:
                costs[i][j] = 0
                continue

            costs[i][j] = _rounded_exponent(int(p), m)

    return costs
