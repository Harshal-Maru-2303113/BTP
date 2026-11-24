"""
ILP Optimal Makespan Solver (PuLP).

Formulates the exact unrelated machine scheduling problem as an integer
linear program to find the true OPT for comparison with the 2-approximation:

    min  C_max
    s.t. sum_j x_ij = 1                  for all i in J
         sum_i p_ij * x_ij <= C_max      for all j in M
         x_ij in {0, 1}

A run that hits the time limit returns its best value with proven=False.
"""

from typing import List, Tuple, Optional
from data_structures import INF


def _branch_and_bound(n, m, P, time_limit_s):
    from validator.bruteforce_comparator import exact_optimal_makespan
    opt, alpha, _, proven = exact_optimal_makespan(n, m, P, time_limit_s=float(time_limit_s))
    return opt, alpha, proven


def ilp_optimal_makespan(
    n: int, m: int,
    P: List[List[int]],
    time_limit_s: int = 60,
) -> Tuple[Optional[int], Optional[List[int]], bool]:
    """
    Solve exact unrelated machine makespan minimization using PuLP.

    Parameters
    ----------
    n, m : int
        Number of jobs and machines.
    P : list[list[int]]
        n × m ToA matrix (INF for infeasible).
    time_limit_s : int
        Solver time limit in seconds.

    Returns
    -------
    (makespan, alpha, proven)
        proven is True only if the solver proved optimality. Falls back to
        branch-and-bound if PuLP or a solver is missing. (None, None, False)
        if the instance is infeasible or no solution was found.
    """
    if not n:
        return 0, [], True
    if any(all(p >= INF for p in row) for row in P):
        return None, None, False

    try:
        import pulp
        solvers = pulp.listSolvers(onlyAvailable=True)
    except ImportError:
        solvers = []
    if not solvers:
        print("[ILP] No PuLP solver available. Using exact branch-and-bound.")
        return _branch_and_bound(n, m, P, time_limit_s)

    prob = pulp.LpProblem("Makespan_Min", pulp.LpMinimize)

    # Decision variables (compatible with PuLP 4.x and < 4.x)
    new_var = getattr(prob, "add_variable", pulp.LpVariable)
    x = {
        (i, j): new_var(f"x_{i}_{j}", cat="Binary")
        for i in range(n) for j in range(m) if P[i][j] < INF
    }
    C_max = new_var("C_max", lowBound=0, cat="Integer")

    # Objective: minimise makespan
    prob += C_max

    # Constraint 1: each job assigned to exactly one machine
    for i in range(n):
        prob += pulp.lpSum(x[i, j] for j in range(m) if (i, j) in x) == 1, f"assign_{i}"

    # Constraint 2: makespan ≥ load on each machine
    for j in range(m):
        assigned_jobs = [i for i in range(n) if (i, j) in x]
        if assigned_jobs:
            prob += (
                pulp.lpSum(P[i][j] * x[i, j] for i in assigned_jobs) <= C_max,
                f"load_{j}",
            )

    outcome = prob.solve(pulp.getSolver(solvers[0], timeLimit=time_limit_s, msg=False))

    if pulp.value(C_max) is None:
        return None, None, False

    alpha = [-1] * n
    for (i, j), var in x.items():
        if pulp.value(var) is not None and pulp.value(var) > 0.5:
            alpha[i] = j
    if any(a < 0 for a in alpha):
        return None, None, False

    # Report the assignment's real makespan so a rounded solver value cannot mislead.
    loads = [0] * m
    for i, j in enumerate(alpha):
        loads[j] += P[i][j]
    if hasattr(outcome, "status"):  # PuLP 4.x returns stats
        proven = outcome.status == pulp.LpSolveStatus.Optimal
    else:  # PuLP 2.x/3.x reports "Optimal" even on a time limit, so check sol_status
        proven = prob.sol_status == pulp.LpSolutionOptimal
    return max(loads), alpha, proven
