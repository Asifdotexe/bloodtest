# bloodtest

Tests Python (`uv`), Rust (`cargo`), and Blood (`anomalyco/blood`) on the same CLI tasks to compare speed, memory, binary size, and how easily an AI coding agent builds and fixes code in each.

Write-up: [Benchmarking Rust vs. Blood vs. Python](https://sayyedasif.com/journals/benchmarking-rust-vs-blood-vs-python/)

## Target environment

* OS: Windows 11 + WSL (Ubuntu)
* Hardware: HP Victus, 8 GB DDR4 RAM, 512 GB SSD
* Toolchains: `uv`, `rustc` / `cargo`, `blood`, `clang`

## Repository layout

```text
bloodtest/
├── AGENTS.md                 # System instruction for coding agents
├── PRD.md                    # Product requirements document
├── README.md                 # Setup, hardware specs, reproduction steps
├── JOURNAL.md                # Unfiltered, timestamped agent engineering log
├── data/
│   ├── logs.ndjson           # Generated (~100 MB, seed=42)
│   ├── docs/                 # 2,000 generated Markdown files (~10-20 MB)
│   └── expected/             # Golden JSON outputs from Python reference
├── scripts/
│   ├── gen_data.py           # Deterministic dataset generator
│   └── run_bench.py          # Warmup + 5 runs, RSS, binary size, CSV/MD output
├── tasks/
│   ├── python/               # uv project (pyproject.toml, Ruff, pytest)
│   ├── rust/                 # Cargo workspace (--release --locked)
│   └── blood/                # Blood modules + unit tests (using MemFs)
└── results/
    ├── raw.csv               # All individual run measurements
    └── summary.md            # Auto-generated comparison tables
```

## Quickstart

1. Generate deterministic datasets:
   ```bash
   uv run scripts/gen_data.py
   ```
2. Run the benchmark suite (1 warmup + 5 timed runs per task and language):
   ```bash
   uv run scripts/run_bench.py
   ```
3. Inspect outputs in `results/raw.csv` and `results/summary.md`
