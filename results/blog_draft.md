# Benchmarking Blood vs. Rust and Python on an 8 GB Laptop

I wanted to see how [Blood](https://blood-lang.org/) ([`anomalyco/blood`](https://github.com/anomalyco/blood), pre-alpha `0.0.26`) holds up against [Python](https://www.python.org/) (`3.14.4` via [`uv`](https://docs.astral.sh/uv/)) and [Rust](https://www.rust-lang.org/) (`1.101.0` via `cargo`) on real CLI workloads, not toy Fibonacci loops. Rust is the obvious systems baseline here. Python is included mostly as a contrast (and partly as a joke) to show what a compiled systems language actually buys you over an interpreted scripting baseline, and to keep us honest when a workload turns out to be disk-bound anyway. I ran everything on an HP Victus with 8 GB RAM inside WSL2 Ubuntu, and I kept a raw log of every compiler error and friction point along the way. All source code, datasets scripts, raw CSV measurements, and the unfiltered engineering journal live in the [`Asifdotexe/bloodtest`](https://github.com/Asifdotexe/bloodtest) repository.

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

*Reading the chart: on `logagg`, Rust and Blood both finish under a second while Python takes 5 seconds; on `montecarlo`, Rust pulls ahead at 71 ms vs. Blood's 222 ms; and on `textscan`, all three converge because opening 2,000 files over WSL2's `/mnt/c/` bridge dominates runtime.*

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

![Peak RSS memory and artifact size](charts/memory_and_binary.png)

*Reading the chart: the dashed red line marks our 16 MB RSS budget, which both Rust and Blood stay comfortably below on every task, while producing binaries around 0.3 MB compared to Python's 54.13 MB `.venv`.*

Two things stood out immediately:

* **Memory footprint and binary size:** Blood's peak RSS matched or beat Rust on every task (`2.16 MB` on a `100.74 MiB` log stream, `2.02 MB` on `textscan`, `13.31 MB` on `montecarlo`). Blood's release binaries (`0.24-0.29 MB`) were also slightly smaller than LTO-stripped Rust binaries (`0.31-0.32 MB`).
* **Where the I/O wall sits:** On CPU-bound `montecarlo`, Rust hit `57.3x` over Python and Blood hit `18.2x`. On `logagg` and `textscan`, both languages hit the WSL2 9P filesystem bridge ceiling under `/mnt/c/`, because opening `2,000` files or streaming `100 MB` across 9P dominates execution time.

## The edit-check-test loop

![T4 developer feedback loop on logagg](charts/t4_edit_check_test.png)

*Reading the chart: `ruff` and `cargo check` give sub-second feedback after a 1-line edit, whereas `blood check` takes 5.8 seconds, though `blood test` actually beats `pytest` on test re-run.*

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

## What to pick and when

If you are choosing between these three for a real CLI project, the data points to a practical split:

* **Pick Python (`uv`)** when iteration speed and small codebases matter most (`37-79` LOC here vs. `96-287` LOC in Rust and Blood, plus `318 ms` lint checks). If your script is mostly waiting on disk or network I/O like `textscan`, the `1.2x-2.2x` runtime difference is rarely worth rewriting it.
* **Pick Rust (`cargo`)** when raw CPU throughput or tight edit-check loops are the bottleneck. Rust was `57.3x` faster than Python (`3.1x` faster than Blood) on `montecarlo`, and `cargo check` (`911.6 ms`) plus `cargo test` (`1362.1 ms`) gave the fastest compiled feedback loop.
* **When the gap is insignificant, pick whichever fits your workflow.** On streaming `logagg`, Rust (`902.2 ms`) and Blood (`985.0 ms`) are within 10% of each other and use almost identical memory (`2.41 MB` vs. `2.16 MB`). Outside tight inner loops, both feel equally fast.

## Credit where it is due, and a caveat

Blood `0.0.26` is an early pre-alpha compiler, so it deserves real credit for what already works today: tiny native binaries (`0.24-0.29 MB`), `2 MB` streaming RSS on a `100 MB` dataset, compile-time ownership without lifetime annotations, and a capability system (`needs { std.sys.Fs }` paired with `std.sys.MemFs` in tests) that makes mocking I/O painless. Even for an AI coding agent, `blood guide` and `blood show --sig` made two of the three tasks compile on the first attempt.

Its main rough edge right now is `blood check` latency (`5.8s`) and memory usage (`374 MB` RSS) during tight edit-check loops. Because Blood is still pre-alpha, it will be well worth re-running this exact benchmark suite as the compiler's incremental checker and optimizer mature.

## Links and resources

* Benchmark repository: [github.com/Asifdotexe/bloodtest](https://github.com/Asifdotexe/bloodtest)
* Blood: [blood-lang.org](https://blood-lang.org/) | [github.com/anomalyco/blood](https://github.com/anomalyco/blood)
* Rust and Cargo: [rust-lang.org](https://www.rust-lang.org/)
* Python: [python.org](https://www.python.org/)
* uv and Ruff: [docs.astral.sh/uv](https://docs.astral.sh/uv/) | [docs.astral.sh/ruff](https://docs.astral.sh/ruff/)
* pytest: [docs.pytest.org](https://docs.pytest.org/)
