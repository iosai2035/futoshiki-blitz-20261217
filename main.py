#!/usr/bin/env python3
"""Futoshiki Blitz: fastest inequality grid solver.

Reads a batch of Futoshiki puzzles and writes the (unique) solution of
each one.  Two input modes are supported:

* Harness mode: if ``/input`` contains ``*.in`` files, every file is
  solved and written to ``/output/<stem>.out`` (``/output`` is created
  when possible).
* Stream mode: otherwise the batch is read from stdin (or from the file
  named by the first command-line argument) and written to stdout.

Input format: line 1 is ``T`` (number of puzzles).  Each puzzle is
``N K``, then ``N`` rows of ``N`` integers (0 = empty, otherwise a given
in 1..N), then ``K`` lines ``r1 c1 r2 c2`` meaning
``grid[r1][c1] < grid[r2][c2]``.  Output is ``N`` lines of
space-separated integers per puzzle, with no separator between puzzles.

Algorithm (stdlib only, deterministic):

* One candidate-domain bitmask per cell (bit ``v`` set <=> value ``v``
  still possible).
* Initial bounds from inequality chains: a cell that must exceed a chain
  of ``d`` cells cannot be below ``d + 1``, and symmetrically for the
  upper bound (longest paths in the inequality DAG).
* Propagation to a fixpoint: singleton values are eliminated from row
  and column peers, inequality bounds-consistency prunes
  ``a < b`` to ``a <= max(b) - 1`` and ``b >= min(a) + 1``, and hidden
  singles in every row/column are assigned.
* Branching picks the minimum-remaining-values cell (smallest domain
  larger than one, ties broken by inequality degree) and recurses on a
  copy of the domain list -- at most 64 small ints, so copying is cheap
  and gives full forward checking through the same propagation.
"""

import gc
import glob
import os
import sys

sys.setrecursionlimit(10000)


def _lowest(mask):
    """Smallest value present in a domain mask."""
    return (mask & -mask).bit_length() - 1


def _highest(mask):
    """Largest value present in a domain mask."""
    return mask.bit_length() - 1


_UNITS_CACHE = {}


def _units_for(n):
    """Row/column units for size n, built once and shared by all puzzles
    of that size in the batch (a batch is usually one size repeated)."""
    units = _UNITS_CACHE.get(n)
    if units is None:
        units = [[r * n + c for c in range(n)] for r in range(n)]
        units += [[r * n + c for r in range(n)] for c in range(n)]
        _UNITS_CACHE[n] = units
    return units


class Puzzle:
    __slots__ = ("n", "cells", "full", "units", "ineq", "degree",
                 "domains0")

    def __init__(self, n, givens, ineq):
        self.n = n
        self.cells = n * n
        self.full = (1 << (n + 1)) - 2  # bits 1..n set
        self.ineq = ineq
        self.units = _units_for(n)

        self.degree = [0] * self.cells
        for a, b in ineq:
            self.degree[a] += 1
            self.degree[b] += 1

        # Longest inequality chains give hard lower/upper bounds:
        # a < b means value(b) >= value(a) + 1, so after relaxing to a
        # fixpoint, lo[i] is 1 + length of the longest chain ending at i
        # and hi[i] is N - length of the longest chain starting at i.
        lo = [1] * self.cells
        hi = [n] * self.cells
        for _ in range(self.cells):
            changed = False
            for a, b in ineq:
                if lo[b] < lo[a] + 1:
                    lo[b] = lo[a] + 1
                    changed = True
                if hi[a] > hi[b] - 1:
                    hi[a] = hi[b] - 1
                    changed = True
            if not changed:
                break

        domains = []
        for i, g in enumerate(givens):
            if g:
                domains.append(1 << g)
            else:
                mask = 0
                for v in range(lo[i], hi[i] + 1):
                    if 1 <= v <= n:
                        mask |= 1 << v
                domains.append(mask)
        self.domains0 = domains

    def propagate(self, dom):
        """Prune domains in place to a fixpoint.  False if contradictory.

        Revision note: the first version scanned every cell's peer list
        for singleton elimination and counted value occurrences cell by
        cell for hidden singles.  Profiling the N=8 benchmark showed
        propagation dominating, so both steps are now bit-parallel over
        each row/column unit (OR-accumulated masks), which cut the
        32-puzzle batch time substantially with identical pruning.
        """
        ineq = self.ineq
        units = self.units
        full = self.full
        while True:
            changed = False

            # Singleton elimination, per unit: OR the singleton values
            # in the unit (a repeat is a contradiction), then strip
            # them from every non-singleton cell of the unit.
            for unit in units:
                taken = 0
                for i in unit:
                    d = dom[i]
                    if d == 0:
                        return False
                    if d & (d - 1) == 0:  # single candidate
                        if taken & d:
                            return False
                        taken |= d
                if taken:
                    keep = ~taken
                    for i in unit:
                        d = dom[i]
                        if d & (d - 1) and d & taken:
                            nd = d & keep
                            if nd == 0:
                                return False
                            dom[i] = nd
                            changed = True

            # Inequality bounds-consistency: a < b.
            for a, b in ineq:
                da = dom[a]
                db = dom[b]
                # a must stay below the largest value b can still take.
                keep_a = (1 << _highest(db)) - 1
                na = da & keep_a
                if na != da:
                    if na == 0:
                        return False
                    dom[a] = na
                    da = na
                    changed = True
                # b must stay above the smallest value a can still take.
                keep_b = ~((1 << (_lowest(da) + 1)) - 1)
                nb = db & keep_b
                if nb != db:
                    if nb == 0:
                        return False
                    dom[b] = nb
                    changed = True

            if changed:
                continue

            # Hidden singles, bit-parallel: ``once`` accumulates values
            # seen in the unit, ``twice`` those seen at least twice, so
            # ``once & ~twice`` is exactly the set of values that fit in
            # a single cell.  A value missing from ``once`` fits nowhere
            # (contradiction); two hidden singles landing in one cell
            # is also a contradiction.
            assigned = False
            for unit in units:
                once = 0
                twice = 0
                for i in unit:
                    d = dom[i]
                    twice |= once & d
                    once |= d
                if once != full:
                    return False
                hidden = once & ~twice
                if not hidden:
                    continue
                for i in unit:
                    bits = dom[i] & hidden
                    if bits and dom[i] != bits:
                        if bits & (bits - 1):
                            return False
                        dom[i] = bits
                        assigned = True
            if not assigned:
                return True

    def search(self, dom):
        """Depth-first search with MRV branching; returns domains or None."""
        if not self.propagate(dom):
            return None

        # Minimum-remaining-values cell, degree as tie-break.
        best = -1
        best_size = self.n + 1
        best_degree = -1
        for i, d in enumerate(dom):
            size = d.bit_count()
            if 1 < size < best_size or (
                size == best_size and size > 1
                and self.degree[i] > best_degree
            ):
                best = i
                best_size = size
                best_degree = self.degree[i]
                if size == 2 and self.degree[i] >= 4:
                    break
        if best < 0:
            return dom  # every cell is a singleton: solved

        mask = dom[best]
        while mask:
            bit = mask & -mask
            mask ^= bit
            child = dom[:]
            child[best] = bit
            solved = self.search(child)
            if solved is not None:
                return solved
        return None

    def solve(self):
        dom = self.search(self.domains0[:])
        if dom is None:
            raise ValueError("puzzle has no solution")
        n = self.n
        rows = []
        for r in range(n):
            rows.append(" ".join(
                str(_lowest(dom[r * n + c])) for c in range(n)))
        return "\n".join(rows)


def solve_batch(text):
    """Solve every puzzle in one input text; return the output text."""
    nums = list(map(int, text.split()))
    if not nums:
        return ""
    pos = 0
    t = nums[pos]
    pos += 1
    out = []
    for _ in range(t):
        n = nums[pos]
        k = nums[pos + 1]
        pos += 2
        givens = nums[pos:pos + n * n]
        pos += n * n
        ineq = []
        for _ in range(k):
            r1, c1, r2, c2 = nums[pos:pos + 4]
            pos += 4
            ineq.append((r1 * n + c1, r2 * n + c2))
        out.append(Puzzle(n, givens, ineq).solve())
    return "\n".join(out) + ("\n" if out else "")


def main(argv):
    gc.disable()
    if len(argv) > 1:
        with open(argv[1], "r", encoding="utf-8") as fh:
            sys.stdout.write(solve_batch(fh.read()))
        return 0

    inputs = sorted(glob.glob("/input/*.in"))
    if inputs:
        try:
            os.makedirs("/output", exist_ok=True)
        except OSError:
            pass
        for path in inputs:
            stem = os.path.splitext(os.path.basename(path))[0]
            with open(path, "r", encoding="utf-8") as fh:
                result = solve_batch(fh.read())
            with open(os.path.join("/output", stem + ".out"), "w",
                      encoding="utf-8") as fh:
                fh.write(result)
        return 0

    data = sys.stdin.read()
    if data.strip():
        sys.stdout.write(solve_batch(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
