"""
Core data structures for the LoRaWAN Hypercycle Scheduler.

All time values are in milliseconds (integer) internally.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple


INF = 10**18  # Sentinel for infeasible ToA entries


@dataclass
class Packet:
    """A real-time packet to be scheduled within the hypercycle."""
    id: int
    release_time: int       # ms – earliest transmission start
    deadline: int            # ms – latest acceptable finish time
    priority: float          # higher = more important
    payload_size: int        # bytes
    device_id: int
    period: int              # ms – repetition period of the parent stream


@dataclass
class Machine:
    """A logical communication resource = (SF, Channel) pair."""
    id: int
    sf: int                  # 7–12
    channel: int             # 0-based channel index

    @property
    def label(self) -> str:
        return f"SF{self.sf}_CH{self.channel}"


@dataclass
class ScheduleEntry:
    """One scheduled transmission in the final output."""
    packet_id: int
    machine_id: int
    start_time: int          # ms
    finish_time: int         # ms
    deadline: int            # ms
    deadline_met: bool
    sf: int
    channel: int
    release_time: int        # ms


@dataclass
class ScheduleResult:
    """Complete output of the scheduling algorithm."""
    entries: List[ScheduleEntry] = field(default_factory=list)
    dropped_packet_ids: List[int] = field(default_factory=list)
    makespan_ms: int = 0         # Timeline span (latest finish time in ms)
    machine_makespan_ms: int = 0 # Phase 1/1.5 machine load makespan (max sum_i p_ij in ms)
    approx_ratio_w: int = 0      # the w* found by binary search
    feasible: bool = False
    energy_stats: dict = field(default_factory=dict) # Phase 1.5 energy metrics
    # Packets in the last Phase 1 run: load <= 2 * w* <= 2 * OPT holds for THIS set.
    phase1_packet_ids: List[int] = field(default_factory=list)

    def add_drop(self, packet_id: int):
        self.dropped_packet_ids.append(packet_id)


@dataclass
class CyclicScheduleResult(ScheduleResult):
    """
    Output of the Cyclic Executive hypercycle scheduler.
    Extends ScheduleResult with carryover metrics and per-cycle breakdown.
    Supports both homogeneous (uniform) and heterogeneous (variable-length) minor cycles.
    """
    recovered_packet_ids: List[int] = field(default_factory=list)
    unrecoverable_dropped_ids: List[int] = field(default_factory=list)
    cycle_results: List[dict] = field(default_factory=list)
    num_minor_cycles: int = 0
    minor_cycle_ms: int = 0  # uniform duration (if all cycles equal), else 0
    minor_cycle_durations_ms: List[int] = field(default_factory=list)  # explicit list of frame durations
    is_homogeneous: bool = True
    carryover_stats: dict = field(default_factory=dict)
