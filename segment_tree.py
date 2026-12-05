"""Segment tree with lazy propagation for range-add / range-max queries.

Used by the demodulation tracker to maintain Ω(t) - the number of
concurrent transmissions at each millisecond slot.

Operations
----------
range_add(l, r, val)   - add *val* to every element in [l, r]
range_max(l, r)        - return max element in [l, r]
last_at_least(l, r, v) - return the last position in [l, r] holding >= v
"""


class SegmentTree:
    """Max segment tree with lazy propagation over integer domain [0, n-1]."""

    __slots__ = ("lazy", "n", "tree")

    def __init__(self, n: int) -> None:
        """Initialize n zero-valued positions."""
        self.n = n
        self.tree = [0] * (4 * n)
        self.lazy = [0] * (4 * n)

    # ------------------------------------------------------------------ #
    #  Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    def _push_down(self, node: int) -> None:
        if self.lazy[node] != 0:
            for child in (2 * node, 2 * node + 1):
                self.tree[child] += self.lazy[node]
                self.lazy[child] += self.lazy[node]
            self.lazy[node] = 0

    def _update(
        self,
        node: int,
        start: int,
        end: int,
        left_bound: int,
        right_bound: int,
        val: int,
    ) -> None:
        if right_bound < start or end < left_bound:
            return
        if left_bound <= start and end <= right_bound:
            self.tree[node] += val
            self.lazy[node] += val
            return
        self._push_down(node)
        mid = (start + end) // 2
        self._update(2 * node, start, mid, left_bound, right_bound, val)
        self._update(2 * node + 1, mid + 1, end, left_bound, right_bound, val)
        self.tree[node] = max(self.tree[2 * node], self.tree[2 * node + 1])

    def _query(
        self,
        node: int,
        start: int,
        end: int,
        left_bound: int,
        right_bound: int,
    ) -> int:
        if left_bound <= start and end <= right_bound:
            return self.tree[node]
        self._push_down(node)
        mid = (start + end) // 2
        if right_bound <= mid:
            return self._query(2 * node, start, mid, left_bound, right_bound)
        if left_bound > mid:
            return self._query(2 * node + 1, mid + 1, end, left_bound, right_bound)
        return max(
            self._query(2 * node, start, mid, left_bound, right_bound),
            self._query(2 * node + 1, mid + 1, end, left_bound, right_bound),
        )

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def range_add(self, l: int, r: int, val: int = 1) -> None:
        """Add *val* to every position in closed interval [l, r]."""
        left = max(l, 0)
        r = min(r, self.n - 1)
        if left > r:
            return
        self._update(1, 0, self.n - 1, left, r, val)

    def range_max(self, l: int, r: int) -> int:
        """Return the maximum value in closed interval [l, r]."""
        left = max(l, 0)
        r = min(r, self.n - 1)
        if left > r:
            return 0
        return self._query(1, 0, self.n - 1, left, r)

    def last_at_least(self, l: int, r: int, value: int) -> int:
        """Return the largest position in [l, r] holding >= value, or -1."""
        left = max(l, 0)
        r = min(r, self.n - 1)
        if left > r:
            return -1
        return self._last(1, 0, self.n - 1, left, r, value)

    def _last(
        self,
        node: int,
        start: int,
        end: int,
        left_bound: int,
        right_bound: int,
        value: int,
    ) -> int:
        if right_bound < start or end < left_bound or self.tree[node] < value:
            return -1
        if start == end:
            return start
        self._push_down(node)
        mid = (start + end) // 2
        right = self._last(2 * node + 1, mid + 1, end, left_bound, right_bound, value)
        if right >= 0:
            return right
        return self._last(2 * node, start, mid, left_bound, right_bound, value)
