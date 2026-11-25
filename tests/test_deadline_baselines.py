"""Decision rules for the four deadline-constrained comparison schedulers."""

from baselines import (
    baseline_earliest_deadline_first,
    baseline_first_fit,
    baseline_next_fit,
    baseline_smallest_sf_first,
)
from data_structures import INF, Machine, Packet


def test_next_fit_keeps_cursor_on_success_and_drop_and_wraps() -> None:
    """An unavailable packet leaves the last successful machine as the cursor."""
    machines = [Machine(j, 7, j) for j in range(3)]
    packets = [Packet(i, i, 10, 1, 1, i, 10) for i in range(5)]
    airtimes = [
        [INF, INF, 1],
        [1, 1, 1],
        [INF, INF, INF],
        [1, 1, 1],
        [1, 1, INF],
    ]
    nf = baseline_next_fit(packets, machines, airtimes, 10)
    ff = baseline_first_fit(packets, machines, airtimes, 10)
    assert nf.dropped_packet_ids == ff.dropped_packet_ids == [2]
    assert [entry.machine_id for entry in nf.entries] == [2, 2, 2, 0]
    assert [entry.machine_id for entry in ff.entries] == [2, 0, 0, 0]


def test_deadline_order_earliest_finish_and_sf_preference() -> None:
    """EDF minimizes finish time, while SF-Greedy selects the lowest viable SF."""
    machines = [Machine(0, 9, 0), Machine(1, 7, 0)]
    packets = [Packet(0, 0, 10, 1, 1, 0, 10), Packet(1, 1, 5, 1, 1, 1, 10)]
    airtimes = [[1, 2], [1, 2]]
    for heuristic, expected in [
        (baseline_first_fit, [(0, 0), (1, 0)]),
        (baseline_next_fit, [(0, 0), (1, 0)]),
        (baseline_earliest_deadline_first, [(1, 0), (0, 0)]),
        (baseline_smallest_sf_first, [(1, 1), (0, 1)]),
    ]:
        result = heuristic(packets, machines, airtimes, 10)
        assert [(e.packet_id, e.machine_id) for e in result.entries] == expected
