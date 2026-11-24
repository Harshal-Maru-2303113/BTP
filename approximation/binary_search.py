"""
Binary search over candidate makespan w  (Theorem 3.4)

Finds a threshold w for which Unsplittable-Truemper produces an
assignment with all loads ≤ 2w, yielding Cost(P, α) ≤ 2·OPT(P).

Published algorithm complexity: O(m² · A · log m · log(w_max - w_min))
"""

from typing import List, Optional, Tuple

from data_structures import INF
from approximation.truemper import unsplittable_truemper


def find_2approx_assignment(
    n: int, m: int,
    P: List[List[int]],
    C: List[List[int]],
    b: float,
    H_ms: Optional[int] = None,
    check_invariants: bool = False,
) -> Tuple[Optional[List[int]], int]:
    """
    Binary search + Unsplittable-Truemper to find assignment with
    makespan ≤ 2 · OPT(P).

    Parameters
    ----------
    n, m : int
        Number of jobs and machines.
    P : List[List[int]]
        n×m ToA matrix (INF for infeasible).
    C : List[List[int]]
        n×m cost matrix.
    b : float
        Rounding base = 1 + 1/m.
    H_ms : Optional[int]
        Optional hypercycle duration in milliseconds.

    Returns
    -------
    (alpha, w_star) :
        alpha = assignment list (or None if all infeasible)
        w_star = the critical w value found by binary search
    """
    if n == 0:
        return [], 0

    # ---- Compute binary search bounds ---- #
    # w_min: every job needs a machine, and OPT >= average minimum load.
    # w_max: all jobs on their fastest machines has load <= sum_min, so OPT <= sum_min.
    min_toas = []
    for i in range(n):
        row_min = min(P[i])
        if row_min >= INF:
            return None, 0  # Infeasible: job i has no usable machine
        min_toas.append(row_min)

    sum_min = sum(min_toas)
    w_min = max(max(min_toas), (sum_min + m - 1) // m)
    w_max = sum_min if H_ms is None else min(H_ms, sum_min)

    if w_max < w_min:
        return None, 0

    # ---- Binary search ---- #
    lo, hi = w_min, w_max
    best_alpha: Optional[List[int]] = None
    best_w = w_max

    while lo <= hi:
        mid = (lo + hi) // 2

        # Run Unsplittable-Truemper for candidate bound mid
        result = unsplittable_truemper(n, m, P, C, mid, b, check_invariants=check_invariants)

        if result is not None:
            # Success: all loads ≤ 2·mid
            best_alpha = list(result)
            best_w = mid
            hi = mid - 1
        else:
            # Failure: OPT > mid
            lo = mid + 1

    if best_alpha is None:
        return None, 0

    return best_alpha, best_w
