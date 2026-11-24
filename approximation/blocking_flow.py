"""
Unsplittable-Blocking-Flow  (Algorithm 1 / Figure 1)

Inner loop of the Gairing–Monien–Woclaw (2007) 2-approximation algorithm.
Pushes discrete jobs along helpful paths from overloaded machines (M⁺)
toward underloaded machines (M⁻) in the admissible shortest-path graph G'_α(w).

The paper obtains O(m · A) using incremental edge lists. This version rebuilds
live level-graph edges after each push.
"""

from typing import List, Tuple, Dict, Optional

from data_structures import INF
from approximation.graph_utils import bfs_heights, get_admissible_successors


def _build_helpful_path(
    n: int, m: int,
    v0_j: int,
    adj: Dict[int, List[int]],
    h: List[float],
    loads: List[int],
    P: List[List[int]],
    w: int,
) -> Optional[List[int]]:
    """
    Construct a helpful path starting from helpful machine v0_j.
    Implements Definition 2.4 of Gairing–Monien–Woclaw (2007).

    A helpful path is an alternating sequence [m₀, j₀, m₁, j₁, ..., m_r]
    where:
      - v₀ = m₀ is a helpful machine of minimum height
      - Each edge is admissible (h(u) = h(v) + 1)
      - Intermediate machines remain in [w+1, 2w] after swap
      - Terminal machine remains ≤ 2w after receiving job

    Returns path list or None if no valid helpful path can be extended.
    """
    path: List[int] = [n + v0_j]
    curr_mach = v0_j

    while True:
        mnode = n + curr_mach
        S_m = get_admissible_successors(mnode, adj, h)
        if not S_m:
            return None
        s_job = S_m[0]
        path.append(s_job)

        S_j = get_admissible_successors(s_job, adj, h)
        if not S_j:
            return None
        next_mnode = S_j[0]
        next_mach = next_mnode - n
        path.append(next_mnode)

        p_pushed = P[s_job][next_mach]
        if p_pushed >= INF:
            return None

        load_next = loads[next_mach]

        # Condition (4): Terminal machine check (receives s_job and stays <= 2w)
        if load_next + p_pushed <= 2 * w:
            return path

        # Condition (3): Intermediate machine check
        S_next = get_admissible_successors(next_mnode, adj, h)
        if not S_next:
            return None
        s_next_job = S_next[0]
        p_give = P[s_next_job][next_mach]
        if p_give >= INF:
            return None

        new_load = load_next + p_pushed - p_give
        if w + 1 <= new_load <= 2 * w:
            curr_mach = next_mach
            continue
        else:
            return None


def unsplittable_blocking_flow(
    n: int, m: int,
    alpha: List[int],
    loads: List[int],
    admissible_adj: Dict[int, List[int]],
    P: List[List[int]],
    w: int,
) -> Tuple[List[int], int]:
    """
    Algorithm 1: Unsplittable-Blocking-Flow.

    Parameters
    ----------
    n, m : int
        Number of jobs and machines.
    alpha : List[int]
        Current assignment (modified in-place).
    loads : List[int]
        Current machine loads (modified in-place).
    admissible_adj : Dict[int, List[int]]
        Adjacency list of the admissible graph G'_α(w).
    P : List[List[int]]
        ToA processing time matrix.
    w : int
        Target makespan parameter.

    Returns
    -------
    (alpha, phases)
    """
    total = n + m
    adj: Dict[int, List[int]] = {u: list(nbrs) for u, nbrs in admissible_adj.items()}
    phases = 0
    while True:
        sinks = [j for j in range(m) if loads[j] <= w]
        h = bfs_heights(total, n, adj, sinks)
        depth = min((h[n + j] for j in range(m) if loads[j] > 2 * w), default=float("inf"))
        if depth == float("inf"):
            break
        phases += 1
        order = sorted((u for u in adj if h[u] <= depth), key=h.__getitem__)
        while True:
            # Discard dead ends in the fixed level graph, starting at live sinks.
            live = {n + j for j in sinks if loads[j] <= w}
            successors = {}
            for u in order:
                if h[u] == 0:
                    continue
                choices = [v for v in adj[u] if v in live and h[u] == h[v] + 1]
                if choices:
                    live.add(u)
                    successors[u] = choices
            if not any(loads[j] > 2 * w and n + j in live and h[n + j] == depth for j in range(m)):
                break
            # Definition 2.3 includes moderately loaded machines. Such a machine
            # can have to send its own job first to make room for an upstream push.
            source = min(
                (j for j in range(m) if n + j in successors
                 and loads[j] >= w + 1 + P[min(successors[n + j])][j]),
                key=lambda j: (h[n + j], j),
            )
            path = _build_helpful_path(n, m, source, successors, h, loads, P, w)
            if path is None:
                raise RuntimeError("Minimum-height helpful machine has no helpful path")

            # Push jobs along the helpful path: [m0, j0, m1, j1, ..., mr]
            num_swaps = (len(path) - 1) // 2
            for k in range(num_swaps):
                job_idx = path[2 * k + 1]
                old_m = path[2 * k] - n
                new_m = path[2 * k + 2] - n

                loads[old_m] -= P[job_idx][old_m]
                loads[new_m] += P[job_idx][new_m]
                alpha[job_idx] = new_m

                # Update adjacency list in admissible graph (reverse edge directions)
                if job_idx in adj[n + old_m]:
                    adj[n + old_m].remove(job_idx)
                if (n + old_m) not in adj[job_idx]:
                    adj[job_idx].append(n + old_m)

                if (n + new_m) in adj[job_idx]:
                    adj[job_idx].remove(n + new_m)
                if job_idx not in adj[n + new_m]:
                    adj[n + new_m].append(job_idx)

    return alpha, phases
