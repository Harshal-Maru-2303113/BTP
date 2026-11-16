"""
Pre-scheduling feasibility bound.

Computes a proven lower bound on the optimal makespan from the ToA matrix alone.
If the bound exceeds H, no assignment fits in the hypercycle and some packet
must be dropped. If it does not, nothing is proven: deadlines and the demod limit
still need the scheduler, so this module never claims that a workload is feasible.
"""

import os
import sys
from typing import Any, Dict, List, Optional

# Ensure repository root is on sys.path for direct script execution
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from data_structures import Packet, Machine, INF
from validator.bruteforce_comparator import theoretical_lower_bound


def compute_feasibility_bound(
    packets: List[Packet],
    machines: List[Machine],
    P: List[List[int]],
    H_ms: int,
    E: Optional[List[List[float]]] = None,
) -> Dict[str, Any]:
    """
    Return the makespan lower bound and a verdict against the hypercycle H_ms.

    Verdict is "INFEASIBLE" when lower bound > H_ms, otherwise "UNDECIDED".
    """
    n = len(packets)
    m = len(machines)
    lower_bound = theoretical_lower_bound(n, m, P) if n else 0

    energy_min_mj = 0.0
    energy_max_mj = 0.0
    if E is not None and lower_bound < INF:
        for row in E:
            finite = [e for e in row if e < INF]
            energy_min_mj += min(finite)
            energy_max_mj += max(finite)

    return {
        "num_packets": n,
        "num_machines": m,
        "lower_bound_opt_ms": lower_bound,
        "hypercycle_duration_ms": H_ms,
        "verdict": "INFEASIBLE" if lower_bound > H_ms else "UNDECIDED",
        "energy_bounds_mj": {
            "min_possible_mj": round(energy_min_mj, 2),
            "max_possible_mj": round(energy_max_mj, 2),
        },
    }


if __name__ == "__main__":
    from config_loader import load_config
    from packet_generator import create_machines, generate_packets
    from lorawan_toa import compute_toa_matrix
    from lorawan_energy import compute_energy_matrix

    cfg = load_config()
    machines = create_machines(cfg)
    packets = generate_packets(cfg, machines)
    P = compute_toa_matrix(packets, machines, cfg)
    E = compute_energy_matrix(packets, machines, cfg, P)

    res = compute_feasibility_bound(
        packets=packets,
        machines=machines,
        P=P,
        H_ms=cfg.network.hypercycle_duration_ms,
        E=E,
    )

    print("=" * 70)
    print("  PRE-SCHEDULING FEASIBILITY BOUND (Theoretical Lower Bound on OPT)")
    print("=" * 70)
    print(f"  Packets (n)               : {res['num_packets']}")
    print(f"  Logical Machines (m)      : {res['num_machines']}")
    print(f"  Theoretical Lower Bound   : {res['lower_bound_opt_ms']} ms")
    print(f"  Hypercycle Horizon (H)    : {res['hypercycle_duration_ms']} ms")
    print(f"  Verdict                   : {res['verdict']}")
    print(f"  Theoretical Min Energy    : {res['energy_bounds_mj']['min_possible_mj']} mJ")
    print("=" * 70)

