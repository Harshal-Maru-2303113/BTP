"""Binary search over candidate makespan w  (Theorem 3.4).

Finds a threshold w for which Unsplittable-Truemper produces an
assignment with all loads ≤ 2w, yielding Cost(P, alpha) ≤ 2·OPT(P).

Published algorithm complexity: O(m² · A · log m · log(w_max - w_min))
"""

from math import gcd

from approximation.truemper import unsplittable_truemper
from data_structures import INF


def find_2approx_assignment(
    n: int,
    m: int,
    P: list[list[int]],
    C: list[list[int]],
    b: float,
    H_ms: int | None = None,
    check_invariants: bool = False,
) -> tuple[list[int] | None, int]:
    """Find an assignment with makespan at most twice OPT(P) by binary search.

    Parameters
    ----------
    n, m : int
        Number of jobs and machines.
    P : List[List[int]]
        n by m ToA matrix (INF for infeasible).
    C : List[List[int]]
        n by m cost matrix.
    b : float
        Rounding base = 1 + 1/m.
    H_ms : Optional[int]
        Optional hypercycle duration in milliseconds.
    check_invariants : bool
        Check reduced costs during each trial assignment.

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
    w_min = max(*min_toas, (sum_min + m - 1) // m)
    w_max = sum_min if H_ms is None else min(H_ms, sum_min)

    if w_max < w_min:
        return None, 0

    # ---- Binary search ---- #
    lo, hi = w_min, w_max
    best_alpha: list[int] | None = None
    best_w = w_max
    quantum = 0
    for row in P:
        if quantum == 1:
            break
        for duration in row:
            if duration < INF:
                quantum = gcd(quantum, duration)
    # All finite processing times and loads are multiples of quantum. The
    # graph and push decisions use only comparisons against w or 2*w.
    threshold_results = {}

    while lo <= hi:
        mid = (lo + hi) // 2

        # Run Unsplittable-Truemper for candidate bound mid
        threshold = 2 * mid // max(1, quantum)
        if threshold not in threshold_results:
            threshold_results[threshold] = unsplittable_truemper(
                n, m, P, C, mid, b, check_invariants=check_invariants,
            )
        result = threshold_results[threshold]

        if result is not None:
            # Success: all loads ≤ 2·mid
            best_alpha = list(result)
            best_w = mid
            hi = mid - 1
        else:
            lo = mid + 1

    if best_alpha is None:
        return None, 0

    return best_alpha, best_w
