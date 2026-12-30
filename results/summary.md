# bloodtest benchmark summary

Differential parity suite: 105/105 cases passed across Python, Rust, and Blood.

## Execution benchmarks (1 warmup + 5 timed runs)

| Task | Language | Median (ms) | Min-Max (ms) | Speedup vs Python | Peak RSS (MB) | Artifact (MB) | LOC | Agent errors |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `logagg` | python | 5070.8 | 5060.3-5073.8 | 1.0x | 23.41 | 54.13 | 37 | 0 |
| `logagg` | rust | 902.2 | 895.4-924.7 | 5.6x | 2.41 | 0.32 | 258 | 0 |
| `logagg` | blood | 985.0 | 982.8-985.4 | 5.1x | 2.16 | 0.29 | 287 | 3 |
| `montecarlo` | python | 4051.0 | 3884.9-4075.0 | 1.0x | 47.67 | 54.13 | 79 | 0 |
| `montecarlo` | rust | 70.7 | 67.2-73.9 | 57.3x | 13.41 | 0.31 | 96 | 0 |
| `montecarlo` | blood | 222.4 | 204.9-234.3 | 18.2x | 13.31 | 0.24 | 121 | 0 |
| `textscan` | python | 6705.4 | 6471.8-8790.0 | 1.0x | 23.16 | 54.13 | 50 | 0 |
| `textscan` | rust | 3113.6 | 3093.1-3154.8 | 2.2x | 2.21 | 0.31 | 113 | 0 |
| `textscan` | blood | 5752.1 | 5728.5-5818.5 | 1.2x | 2.02 | 0.28 | 192 | 0 |

## T4 edit-check-test loop (`logagg`)

| Language | Cold build (ms) | Incremental check (ms) | Test re-run (ms) |
| --- | ---: | ---: | ---: |
| python | 203.4 | 318.0 | 2856.5 |
| rust | 118.2 | 911.6 | 1362.1 |
| blood | 3892.2 | 5799.5 | 2422.0 |
