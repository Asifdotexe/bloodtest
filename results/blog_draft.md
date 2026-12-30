# Benchmarking Blood vs. Rust and Python on an 8 GB Laptop

I wanted to see how Blood (`anomalyco/blood`, pre-alpha `0.0.26`) holds up against Python (`3.14.4` via `uv`) and Rust (`1.101.0` via `cargo`) on real CLI workloads, not toy Fibonacci loops. I ran everything on an HP Victus with 8 GB RAM inside WSL2 Ubuntu, and I kept a raw log of every compiler error and friction point along the way.

Two questions drove the test:

1. Can Blood match Rust on runtime speed and low memory?
2. How does it feel for an AI coding agent to write, typecheck, and fix Blood code from scratch?

## The four tasks

Every language implementation used the same CLI flags and had to pass 105 randomized and adversarial differential parity tests (byte-exact JSON, or `1e-6` relative tolerance for floats):

* `logagg`: stream a 100.74 MiB NDJSON log file (`771,436` lines), filter `status >= 400`, count errors per endpoint, and return the top 20.
* `montecarlo`: run `5,000,000` seeded (`42`) SplitMix64 cyber-loss trials and compute mean, VaR 95, and TVaR 99.
* `textscan`: recursively walk `2,000` Markdown files and count matches across three fixed secret patterns.
* `edit-check-test`: apply a 1-line edit in `logagg`, then time cold build, incremental check (`ruff`, `cargo check`, `blood check`), and test re-run (`pytest`, `cargo test`, `blood test`).

## Runtime and memory results

![Execution wall time by task](charts/runtime_comparison.png)

All measurements are medians over 5 timed runs after 1 warmup run, with peak RSS captured via `/usr/bin/time -v`:

| Task | Language | Median (ms) | Speedup vs Python | Peak RSS (MB) | Binary / Env (MB) | LOC |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `logagg` | Python | 5070.8 | 1.0x | 23.41 | 54.13 | 37 |
| `logagg` | Rust | 902.2 | 5.6x | 2.41 | 0.32 | 258 |
| `logagg` | Blood | 985.0 | 5.1x | 2.16 | 0.29 | 287 |
| `montecarlo` | Python | 4051.0 | 1.0x | 47.67 | 54.13 | 79 |
| `montecarlo` | Rust | 70.7 | 57.3x | 13.41 | 0.31 | 96 |
| `montecarlo` | Blood | 222.4 | 18.2x | 13.31 | 0.24 | 121 |
| `textscan` | Python | 6705.4 | 1.0x | 23.16 | 54.13 | 50 |
| `textscan` | Rust | 3113.6 | 2.2x | 2.21 | 0.31 | 113 |
| `textscan` | Blood | 5752.1 | 1.2x | 2.02 | 0.28 | 192 |

Two things stood out immediately:

* **Memory footprint and binary size:** Blood's peak RSS matched or beat Rust on every task (`2.16 MB` on a `100.74 MiB` log stream, `2.02 MB` on `textscan`, `13.31 MB` on `montecarlo`). Blood's release binaries (`0.24-0.29 MB`) were also slightly smaller than LTO-stripped Rust binaries (`0.31-0.32 MB`).
* **Where the I/O wall sits:** On CPU-bound `montecarlo`, Rust hit `57.3x` over Python and Blood hit `18.2x`. On `logagg` and `textscan`, both languages hit the WSL2 9P filesystem bridge ceiling under `/mnt/c/`, because opening `2,000` files or streaming `100 MB` across 9P dominates execution time.

![Peak RSS memory and artifact size](charts/memory_and_binary.png)

## The edit-check-test loop

![T4 developer feedback loop on logagg](charts/t4_edit_check_test.png)

| Language | Cold build (ms) | Incremental check (ms) | Test re-run (ms) |
| --- | ---: | ---: | ---: |
| Python | 203.4 | 318.0 | 2856.5 |
| Rust | 118.2 | 911.6 | 1362.1 |
| Blood | 3892.2 | 5799.5 | 2422.0 |

`blood check` took `5799.5 ms` (`374.31 MB` peak RSS) after a 1-line edit, compared to `911.6 ms` for `cargo check` and `318.0 ms` for `ruff`. On the other hand, `blood test` (`2422.0 ms`) beat `pytest` (`2856.5 ms`), and Blood's built-in `std.sys.MemFs` layer made filesystem unit tests clean without touching disk.

## Pre-alpha friction log

Out of the three Blood tasks, `montecarlo` and `textscan` compiled and passed parity on the first try (`0` errors). `logagg` hit 3 compiler errors before passing:

1. **Linear file descriptors on `?` paths:** `let fd = std.sys.Fs.open(...)` triggered `rejected linear_not_consumed: linear value fd must be consumed before scope exit` because `?` inside the read loop could return early.
2. **`errdefer` vs. trailing `close`:** Adding `errdefer { let _ = try std.sys.Fs.close(move fd) }` alongside a trailing `close(move fd)` triggered `use_after_move`. Switching to a single `defer` solved both paths cleanly.
3. **Method placement:** `std.sys.Fs.write_text` was rejected with a hint pointing to `std.sys.write_text`.

Running `blood guide` and `blood show <symbol> --sig` before writing code kept guesswork low and avoided syntax hallucinations.

## Takeaway

For a `0.0.26` pre-alpha language, Blood already produces tiny native binaries (`0.24-0.29 MB`), holds streaming RSS around `2 MB` on a `100 MB` dataset, and ships a practical capability/effect system (`needs { std.sys.Fs }` + `std.sys.MemFs` in tests). Its main rough edge right now is `blood check` latency (`5.8s`) and RSS (`374 MB`) during tight edit-check loops, where `cargo check` is still 6x faster.
