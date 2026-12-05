"""Configuration loader with validation.

Reads config.json and converts raw values into typed objects that the rest
of the codebase consumes.
"""

import json
import math
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path


def milliseconds(seconds: float) -> int:
    """Convert a whole number of milliseconds expressed in seconds."""
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float, Decimal)):
        msg = "Duration must be numeric"
        raise TypeError(msg)
    value = Decimal(str(seconds)) * 1000
    if not value.is_finite() or value != value.to_integral_value():
        msg = f"Duration must be an exact number of milliseconds: {seconds}"
        raise ValueError(msg)
    return int(value)


@dataclass
class NetworkConfig:
    """Channel set, spreading factors, duty cycle, and scheduling horizon."""

    num_channels: int
    spreading_factors: list[int]
    hypercycle_duration_s: float
    hypercycle_duration_ms: int = 0  # derived
    # Max airtime / period per device (EU868 868.0-868.6 MHz: 0.01). None disables.
    duty_cycle_limit: float | None = None

    def __post_init__(self) -> None:
        """Convert configured seconds to integer milliseconds."""
        self.hypercycle_duration_ms = milliseconds(self.hypercycle_duration_s)


@dataclass
class GatewayConfig:
    """Receiver concurrency limits at the gateway."""

    max_concurrent_demodulations: int


@dataclass
class TrafficConfig:
    """Device, payload, period, priority, and seed settings."""

    num_end_devices: int
    payload_sizes_bytes: list[int]
    periods_s: list[float]
    priority_range: list[float]
    seed: int
    deadline_slack_factor: float  # deadline = release + slack * ToA_min


@dataclass
class LoRaPhyConfig:
    """Physical-layer settings used by the airtime model."""

    bandwidth_hz: int
    coding_rate: int  # 1–4 (maps to 4/5 .. 4/8)
    preamble_symbols: int
    crc_enabled: bool
    explicit_header: bool
    low_data_rate_optimize: str  # "auto" | "on" | "off"


@dataclass
class ValidationConfig:
    """Select the optional schedule validation checks."""

    run_ilp_comparison: bool
    check_invariants: bool


@dataclass
class EnergyConfig:
    """LoRaWAN Class A energy consumption parameters (Casals et al. 2017)."""

    enable_energy_optimization: bool = True
    supply_voltage_v: float = 3.3
    i_tx_a: float = 0.044  # 44 mA
    i_rx_a: float = 0.0115  # 11.5 mA
    i_stby_a: float = 0.0016  # 1.6 mA
    i_sleep_a: float = 2.0e-6  # 2 uA
    i_mcu_a: float = 0.005  # 5 mA
    t_mcu_s: float = 0.05  # 50 ms
    i_sens_a: float = 0.003  # 3 mA
    t_sens_s: float = 0.1  # 100 ms
    t_rx_s: float = 0.03  # 30 ms


@dataclass
class OutputConfig:
    """Destinations for schedule and statistics JSON files."""

    schedule_file: str
    stats_file: str


@dataclass
class CyclicExecutiveConfig:
    """Multi-cycle executive configuration nested under the major hypercycle."""

    enable_cyclic_mode: bool = False
    minor_cycle_duration_s: float = 10.0
    minor_cycle_durations_s: list[float] | None = (
        None  # None for uniform cycles, or list of durations for variable-length cycles
    )
    enable_packet_carryover: bool = True
    max_carryover_cycles: int = 3
    carryover_priority_boost: float = 0.0
    deadline_mode: str = (
        "period"  # "period" (D = r + T) | "slack" (D = r + slack * min_ToA)
    )
    minor_cycle_duration_ms: int = 0  # derived (default / uniform duration)
    minor_cycle_durations_ms: list[int] = field(
        default_factory=list,
    )  # derived (heterogeneous durations if specified)

    def __post_init__(self) -> None:
        """Convert configured seconds to integer milliseconds."""
        self.minor_cycle_duration_ms = milliseconds(self.minor_cycle_duration_s)
        if self.minor_cycle_durations_s:
            self.minor_cycle_durations_ms = [
                milliseconds(d) for d in self.minor_cycle_durations_s
            ]
        else:
            self.minor_cycle_durations_ms = []


@dataclass
class SimConfig:
    """Top-level configuration container."""

    network: NetworkConfig
    gateway: GatewayConfig
    traffic: TrafficConfig
    lora_phy: LoRaPhyConfig
    toa_mode: str  # "real" | "synthetic"
    validation: ValidationConfig
    output: OutputConfig
    energy: EnergyConfig = field(default_factory=EnergyConfig)
    cyclic_executive: CyclicExecutiveConfig = field(
        default_factory=CyclicExecutiveConfig,
    )

    @property
    def num_machines(self) -> int:
        """Return the number of channel and spreading-factor pairs."""
        return self.network.num_channels * len(self.network.spreading_factors)


def load_config(path: str = "config.json", *, cyclic_override: bool = False) -> SimConfig:
    """Load and validate simulation configuration from a JSON file."""
    if not Path(path).is_file():
        msg = f"Config file not found: {path}"
        raise FileNotFoundError(msg)

    with Path(path).open() as f:
        raw = json.load(f)

    net = raw["network"]
    gw = raw["gateway"]
    traf = raw["traffic"]
    phy = raw["lora_phy"]
    val = raw.get("validation", {})
    out = raw.get("output", {})
    nrg = raw.get("energy", {})
    cyc = raw.get("cyclic_executive", {})

    config = SimConfig(
        network=NetworkConfig(
            num_channels=net["num_channels"],
            spreading_factors=net["spreading_factors"],
            hypercycle_duration_s=net["hypercycle_duration_s"],
            duty_cycle_limit=net.get("duty_cycle_limit"),
        ),
        gateway=GatewayConfig(
            max_concurrent_demodulations=gw["max_concurrent_demodulations"],
        ),
        traffic=TrafficConfig(
            num_end_devices=traf["num_end_devices"],
            payload_sizes_bytes=traf["payload_sizes_bytes"],
            periods_s=traf["periods_s"],
            priority_range=traf["priority_range"],
            seed=traf["seed"],
            deadline_slack_factor=traf.get("deadline_slack_factor", 1.5),
        ),
        lora_phy=LoRaPhyConfig(
            bandwidth_hz=phy["bandwidth_hz"],
            coding_rate=phy["coding_rate"],
            preamble_symbols=phy["preamble_symbols"],
            crc_enabled=phy["crc_enabled"],
            explicit_header=phy["explicit_header"],
            low_data_rate_optimize=phy.get("low_data_rate_optimize", "auto"),
        ),
        toa_mode=raw.get("toa_mode", "real"),
        validation=ValidationConfig(
            run_ilp_comparison=val.get("run_ilp_comparison", False),
            check_invariants=val.get("check_invariants", True),
        ),
        output=OutputConfig(
            schedule_file=out.get("schedule_file", "output/schedule.json"),
            stats_file=out.get("stats_file", "output/stats.json"),
        ),
        energy=EnergyConfig(
            enable_energy_optimization=nrg.get("enable_energy_optimization", True),
            supply_voltage_v=nrg.get("supply_voltage_v", 3.3),
            i_tx_a=nrg.get("i_tx_a", 0.044),
            i_rx_a=nrg.get("i_rx_a", 0.0115),
            i_stby_a=nrg.get("i_stby_a", 0.0016),
            i_sleep_a=nrg.get("i_sleep_a", 2.0e-6),
            i_mcu_a=nrg.get("i_mcu_a", 0.005),
            t_mcu_s=nrg.get("t_mcu_s", 0.05),
            i_sens_a=nrg.get("i_sens_a", 0.003),
            t_sens_s=nrg.get("t_sens_s", 0.1),
            t_rx_s=nrg.get("t_rx_s", 0.03),
        ),
        cyclic_executive=CyclicExecutiveConfig(
            enable_cyclic_mode=cyc.get("enable_cyclic_mode", False),
            minor_cycle_duration_s=cyc.get("minor_cycle_duration_s", 10.0),
            minor_cycle_durations_s=cyc.get("minor_cycle_durations_s", None),
            enable_packet_carryover=cyc.get("enable_packet_carryover", True),
            max_carryover_cycles=cyc.get("max_carryover_cycles", 3),
            carryover_priority_boost=cyc.get("carryover_priority_boost", 0.0),
            deadline_mode=cyc.get("deadline_mode", "period"),
        ),
    )

    if cyclic_override:
        config.cyclic_executive.enable_cyclic_mode = True
    _validate_physical_settings(config)
    schedule = Path(config.output.schedule_file).resolve()
    stats = Path(config.output.stats_file).resolve()
    if schedule == stats or (schedule.exists() and stats.exists() and schedule.samefile(stats)):
        msg = "Schedule and statistics require distinct output files"
        raise ValueError(msg)
    _validate_network(config)
    _validate_traffic(config)
    _validate_cycles(config)
    return config


def _validate_physical_settings(config: SimConfig) -> None:
    phy, energy = config.lora_phy, config.energy
    if phy.low_data_rate_optimize not in ("auto", "on", "off"):
        msg = "low_data_rate_optimize must be auto, on or off"
        raise ValueError(msg)
    flags = (phy.crc_enabled, phy.explicit_header, energy.enable_energy_optimization,
             config.validation.check_invariants, config.validation.run_ilp_comparison,
             config.cyclic_executive.enable_cyclic_mode, config.cyclic_executive.enable_packet_carryover)
    if any(type(value) is not bool for value in flags):
        msg = "Configuration flags require JSON booleans"
        raise ValueError(msg)
    for name, value in vars(energy).items():
        if name == "enable_energy_optimization":
            continue
        if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
            msg = f"{name} requires a finite nonnegative value"
            raise ValueError(msg)
    if energy.supply_voltage_v <= 0 or energy.t_rx_s <= 0:
        msg = "Supply voltage and receive-window duration must be positive"
        raise ValueError(msg)
    if type(phy.preamble_symbols) is not int or phy.preamble_symbols <= 0:
        msg = "preamble_symbols must be a positive integer"
        raise ValueError(msg)
    if type(phy.bandwidth_hz) not in (int, float) or not math.isfinite(phy.bandwidth_hz):
        msg = "bandwidth_hz must be finite"
        raise ValueError(msg)


def _validate_network(config: SimConfig) -> None:
    net = config.network
    if net.num_channels <= 0 or net.hypercycle_duration_ms <= 0:
        msg = "A positive channel count and millisecond horizon are required"
        raise ValueError(msg)
    if (
        not net.spreading_factors
        or len(set(net.spreading_factors)) != len(net.spreading_factors)
        or any(sf not in range(7, 13) for sf in net.spreading_factors)
    ):
        msg = "spreading_factors must be distinct values from 7 to 12"
        raise ValueError(msg)
    if net.duty_cycle_limit is not None and not 0 < net.duty_cycle_limit <= 1:
        msg = "duty_cycle_limit must be in (0, 1] or null"
        raise ValueError(msg)


def _validate_traffic(config: SimConfig) -> None:
    traf = config.traffic
    cyc = config.cyclic_executive
    if config.gateway.max_concurrent_demodulations <= 0 or traf.num_end_devices <= 0:
        msg = "Positive demodulator and device counts are required"
        raise ValueError(msg)
    if not traf.periods_s or any(milliseconds(p) <= 0 for p in traf.periods_s):
        msg = "periods_s must contain positive millisecond periods"
        raise ValueError(msg)
    if not traf.payload_sizes_bytes or any(
        size < 0 for size in traf.payload_sizes_bytes
    ):
        msg = "payload_sizes_bytes must contain nonnegative payload sizes"
        raise ValueError(msg)
    bounds_count = 2
    if (
        len(traf.priority_range) != bounds_count
        or traf.priority_range[0] > traf.priority_range[1]
    ):
        msg = "priority_range must contain an ordered pair"
        raise ValueError(msg)
    if traf.deadline_slack_factor < 1 or cyc.deadline_mode not in ("period", "slack"):
        msg = "Select period or slack deadlines with deadline_slack_factor >= 1"
        raise ValueError(msg)


def _validate_cycles(config: SimConfig) -> None:
    net = config.network
    cyc = config.cyclic_executive
    phy = config.lora_phy
    if config.toa_mode not in ("real", "synthetic"):
        msg = "toa_mode must be real or synthetic"
        raise ValueError(msg)
    if phy.bandwidth_hz <= 0 or type(phy.coding_rate) is not int or phy.coding_rate not in range(1, 5):
        msg = "A positive bandwidth and coding rate 1 to 4 are required"
        raise ValueError(msg)
    if cyc.enable_cyclic_mode:
        if cyc.minor_cycle_durations_ms:
            if (
                min(cyc.minor_cycle_durations_ms) <= 0
                or sum(cyc.minor_cycle_durations_ms) != net.hypercycle_duration_ms
            ):
                msg = (
                    "Positive minor cycle durations must sum to the hypercycle duration"
                )
                raise ValueError(msg)
        elif (
            cyc.minor_cycle_duration_ms <= 0
            or net.hypercycle_duration_ms % cyc.minor_cycle_duration_ms
        ):
            msg = (
                "Hypercycle duration must be divisible by a positive minor "
                "cycle duration"
            )
            raise ValueError(msg)
