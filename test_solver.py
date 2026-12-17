#!/usr/bin/env python3
"""Tests for the Futoshiki Blitz solver (stdlib only).

Run with:  python3 test_solver.py
Also discoverable by unittest:  python3 -m unittest test_solver -v
"""

import random
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from main import solve_batch

HERE = Path(__file__).resolve().parent

SAMPLE_IN = """\
1
4 6
0 0 0 0
3 0 0 0
4 0 0 0
0 0 0 0
0 0 0 1
0 1 0 2
0 2 0 3
1 2 1 3
2 3 2 2
3 1 3 0
"""

SAMPLE_OUT = """\
1 2 3 4
3 4 1 2
4 3 2 1
2 1 4 3
"""


def random_latin(n, rng):
    """Random Latin square: permute rows, columns and symbols of the
    cyclic square.  Fast and always valid."""
    rows = list(range(n))
    cols = list(range(n))
    syms = list(range(1, n + 1))
    rng.shuffle(rows)
    rng.shuffle(cols)
    rng.shuffle(syms)
    return [[syms[(rows[r] + cols[c]) % n] for c in range(n)]
            for r in range(n)]


def make_puzzle(n, rng, givens_count, ineq_count):
    """Build a puzzle from a known solution.

    Returns (input_text_without_T, solution, givens, inequalities).
    The puzzle need not have a unique solution for validity testing --
    any grid the solver returns must still be Latin, respect the givens
    and satisfy every inequality.
    """
    sol = random_latin(n, rng)
    cells = [(r, c) for r in range(n) for c in range(n)]
    given_cells = set(rng.sample(cells, min(givens_count, n * n)))
    givens = [[sol[r][c] if (r, c) in given_cells else 0
               for c in range(n)] for r in range(n)]

    # True inequalities between orthogonal neighbours.
    pairs = []
    for r in range(n):
        for c in range(n):
            for dr, dc in ((0, 1), (1, 0)):
                r2, c2 = r + dr, c + dc
                if r2 < n and c2 < n:
                    if sol[r][c] < sol[r2][c2]:
                        pairs.append((r, c, r2, c2))
                    else:
                        pairs.append((r2, c2, r, c))
    rng.shuffle(pairs)
    ineq = pairs[:ineq_count]

    lines = [f"{n} {len(ineq)}"]
    lines += [" ".join(map(str, row)) for row in givens]
    lines += [" ".join(map(str, q)) for q in ineq]
    return "\n".join(lines), sol, givens, ineq


def check_solution(test, text, n, givens, ineq):
    rows = [[int(x) for x in line.split()]
            for line in text.strip().splitlines()]
    test.assertEqual(len(rows), n)
    want = set(range(1, n + 1))
    for r in range(n):
        test.assertEqual(set(rows[r]), want, f"row {r} not Latin")
        test.assertEqual({rows[rr][r] for rr in range(n)}, want,
                         f"column {r} not Latin")
        for c in range(n):
            if givens[r][c]:
                test.assertEqual(rows[r][c], givens[r][c],
                                 "given overwritten")
    for r1, c1, r2, c2 in ineq:
        test.assertLess(rows[r1][c1], rows[r2][c2],
                        f"inequality {r1},{c1} < {r2},{c2} violated")
    return rows


class TestSample(unittest.TestCase):
    def test_public_sample_exact(self):
        self.assertEqual(solve_batch(SAMPLE_IN), SAMPLE_OUT)

    def test_sample_via_stdin_subprocess(self):
        proc = subprocess.run(
            [sys.executable, str(HERE / "main.py")],
            input=SAMPLE_IN, capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, SAMPLE_OUT)

    def test_sample_via_argv_file(self):
        # Simulates the harness file mode without touching /input:
        # a batch file passed as argv[1] is solved to stdout.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.in"
            path.write_text(SAMPLE_IN, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(HERE / "main.py"), str(path)],
                capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, SAMPLE_OUT)


class TestGenerated(unittest.TestCase):
    def test_all_sizes(self):
        rng = random.Random(20261217)
        for n in range(4, 9):
            for trial in range(6):
                givens = max(2, n * n // 4)
                ineq = n * 3
                body, _sol, given_grid, ineq_list = make_puzzle(
                    n, rng, givens, ineq)
                with self.subTest(n=n, trial=trial):
                    out = solve_batch(f"1\n{body}\n")
                    check_solution(self, out, n, given_grid, ineq_list)

    def test_batch_of_many(self):
        rng = random.Random(99)
        specs = []
        bodies = []
        for _ in range(12):
            n = rng.randint(4, 8)
            body, _sol, given_grid, ineq_list = make_puzzle(
                n, rng, n * n // 3, n * 4)
            bodies.append(body)
            specs.append((n, given_grid, ineq_list))
        out = solve_batch(f"{len(bodies)}\n" + "\n".join(bodies) + "\n")
        lines = out.strip().splitlines()
        pos = 0
        for n, given_grid, ineq_list in specs:
            chunk = "\n".join(lines[pos:pos + n])
            pos += n
            check_solution(self, chunk, n, given_grid, ineq_list)
        self.assertEqual(pos, len(lines), "extra output lines")

    def test_sparse_hard_n8(self):
        rng = random.Random(424242)
        body, _sol, given_grid, ineq_list = make_puzzle(8, rng, 8, 36)
        start = time.perf_counter()
        out = solve_batch(f"1\n{body}\n")
        elapsed = time.perf_counter() - start
        check_solution(self, out, 8, given_grid, ineq_list)
        print(f"\n[sparse N=8] solved in {elapsed * 1000:.1f} ms")
        self.assertLess(elapsed, 5.0)

    def test_full_batch_32_n8_timing(self):
        # Worst-case shape: T=32, all N=8, sparse givens (8..14) and
        # 20..40 inequalities each.  Must stay well under 2 s total.
        rng = random.Random(1)
        bodies, specs = [], []
        for i in range(32):
            body, _sol, given_grid, ineq_list = make_puzzle(
                8, rng, 8 + i % 7, 20 + (i * 7) % 21)
            bodies.append(body)
            specs.append((given_grid, ineq_list))
        start = time.perf_counter()
        out = solve_batch("32\n" + "\n".join(bodies) + "\n")
        elapsed = time.perf_counter() - start
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 32 * 8)
        for i, (given_grid, ineq_list) in enumerate(specs):
            check_solution(self, "\n".join(lines[i * 8:(i + 1) * 8]),
                           8, given_grid, ineq_list)
        print(f"\n[batch 32xN=8] solved in {elapsed * 1000:.1f} ms")
        self.assertLess(elapsed, 2.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
