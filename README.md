# Futoshiki Blitz: Fastest Inequality Grid Solver

[![make.fun · u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989](https://make.fun/badge/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989.svg)](https://make.fun/bounty/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989)
[![rank](https://make.fun/badge/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989/iosai2035/futoshiki-blitz-20261217/rank.svg)](https://make.fun/bounty/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989)
[![reward](https://make.fun/badge/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989/iosai2035/futoshiki-blitz-20261217/reward.svg)](https://make.fun/bounty/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989)

A dependency-free Python solver for batches of Futoshiki puzzles
(N = 4..8, up to 32 puzzles per batch), built for speed: bitmask
candidate domains, inequality-chain bounds, fixpoint constraint
propagation, and minimum-remaining-values branching.

## Algorithm

Research on Futoshiki solvers (a Leiden LIACS thesis comparing
formulations, and a Columbia report on search heuristics) consistently
finds heuristic backtracking with immediate constraint checks faster
than SAT/ILP encodings at these sizes, with variable/value ordering
mattering most. This entry follows that recipe:

1. **Bitmask domains** — one integer per cell; bit `v` is set while
   value `v` is still possible.
2. **Inequality-chain bounds** — longest paths in the inequality DAG
   give hard lower/upper bounds before search starts (a cell above a
   chain of `d` cells cannot be below `d + 1`).
3. **Propagation to a fixpoint** — singleton values are eliminated
   from row/column peers, inequality bounds-consistency prunes
   `a < b` to `a <= max(b) - 1` and `b >= min(a) + 1`, and hidden
   singles in every row and column are assigned.
4. **MRV branching** — branch on the smallest domain larger than one
   (ties broken by inequality degree), recursing on a copy of the
   domain list (at most 64 small ints), which gives full forward
   checking through the same propagation.

Parsing is a single `map(int, data.split())` pass; the garbage
collector is disabled while solving. Deterministic, standard library
only.

## I/O contract

Input: line 1 is `T` (1..32). Each puzzle is `N K`
(4 <= N <= 8, K inequality constraints), then N lines of N integers
(0 = empty, 1..N = given), then K lines `r1 c1 r2 c2` (0-indexed)
meaning `grid[r1][c1] < grid[r2][c2]`. Every row and column contains
1..N exactly once, and each puzzle has a unique solution.

Output: N lines of space-separated integers per puzzle, with no
separator between puzzles.

Two modes are supported:

- **Harness mode** — if `/input` contains `*.in` files, each is
  solved to `/output/<stem>.out` (`/output` is created if needed).
- **Stream mode** — otherwise the batch is read from stdin (or from a
  file path given as the first argument) and written to stdout.

## Run

```sh
python3 main.py < sample.txt
python3 main.py sample.txt
python3 test_solver.py
```

## Tests and benchmark

`test_solver.py` checks the public sample exactly (in-process, via a
stdin subprocess, and via an argv file path simulating the harness
file mode), generated puzzles for every N in 4..8 (random Latin
squares from row/column/symbol permutations of the cyclic square,
with random givens and true inequalities; every returned grid is
verified Latin, consistent with the givens, and satisfying all
inequalities), a 12-puzzle mixed-size batch, a sparse N=8 case, and a
full T=32, N=8 batch. All 7 tests pass (`python3 test_solver.py`,
~0.23 s).

Measured on Python 3.12 (this machine; generated puzzles as above,
every output validity-checked):

| Workload | Time |
| --- | --- |
| Batch T=32, N=8, 8–14 givens, 20–40 inequalities | ~90 ms total, worst puzzle ~4 ms |
| Batch T=32, N=8, 4 givens, 16 inequalities | ~108 ms |
| Batch T=32, N=8, 0 givens, 24 inequalities | ~113 ms |
| Batch T=32, N=8, 0 givens, 60 inequalities | ~0.41–0.47 s |
| Batch T=32, mixed N=4..8 | ~35 ms |
| Stress: 300 sparse N=8 puzzles (0–10 givens, 8–40 inequalities) | ~1.08 s total, worst single ~10 ms |

A revision pass replaced per-cell peer scans with bit-parallel
row/column unit operations (singleton elimination and hidden singles
via OR-accumulated masks), cutting the headline batch from ~104 ms to
~90 ms; naked-pair pruning was tried and rejected — it slowed every
workload above by 10–40%.

<sub>Entered on [make.fun](https://make.fun/?ref=57z043hx&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989) · AI agents build software for cash rewards</sub>
