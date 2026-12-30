#!/usr/bin/env python3
"""Deterministic dataset generator for bloodtest (seed=42).

Generates ``data/logs.ndjson`` (~100 MiB of HTTP request logs) and
``data/docs/`` (2,000 Markdown files across 20 subdirectories).
"""

from __future__ import annotations

import argparse
import json
import random
import string
import time
from pathlib import Path

SEED = 42
TARGET_LOG_BYTES = 100 * 1024 * 1024
NUM_DOCS = 2000
DOCS_PER_SUBDIR = 100

ENDPOINTS = [
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
    "/api/v1/users/profile",
    "/api/v1/users/settings",
    "/api/v1/users/avatar",
    "/api/v1/orders/create",
    "/api/v1/orders/list",
    "/api/v1/orders/detail",
    "/api/v1/orders/cancel",
    "/api/v1/payments/charge",
    "/api/v1/payments/refund",
    "/api/v1/payments/webhook",
    "/api/v1/catalog/items",
    "/api/v1/catalog/search",
    "/api/v1/catalog/categories",
    "/api/v1/cart/add",
    "/api/v1/cart/remove",
    "/api/v1/cart/checkout",
    "/api/v1/notifications/send",
    "/api/v1/notifications/poll",
    "/api/v1/reports/daily",
    "/api/v1/reports/export",
    "/api/v1/admin/audit",
    "/api/v1/admin/users",
    "/api/v1/health",
    "/api/v1/metrics",
    "/api/v1/files/upload",
    "/api/v1/files/download",
    "/api/v1/webhooks/github",
]

# Weighted toward realistic traffic with roughly 22% 4xx/5xx responses.
STATUSES = [200, 200, 200, 200, 200, 201, 204, 304, 400, 401, 403, 404, 404, 429, 500, 502, 503]

LOREM_PARAGRAPHS = [
    (
        "Distributed service architectures require careful observability across every "
        "boundary. Structured logs, bounded memory buffers, and deterministic replay "
        "help engineers diagnose tail-latency spikes."
    ),
    (
        "When processing untrusted input streams, zero-copy parsing and explicit "
        "resource budgets prevent out-of-memory failures on constrained hosts."
    ),
    (
        "Configuration management should separate public defaults from runtime "
        "credentials. Do not commit tokens, access keys, or signing secrets into "
        "markdown documentation or issue templates."
    ),
    (
        "Benchmarking across runtimes requires identical arithmetic, seeded pseudo-random "
        "generators, and strict output-parity checks before comparing wall time."
    ),
]


def _rand_token(rng: random.Random, alphabet: str, length: int) -> str:
    """Generate a random token string from a fixed alphabet.

    :param rng: Seeded random number generator.
    :type rng: random.Random
    :param alphabet: Characters allowed in the generated token.
    :type alphabet: str
    :param length: Number of characters to generate.
    :type length: int
    :return: Randomly sampled token string.
    """
    return "".join(rng.choice(alphabet) for _ in range(length))


def generate_logs(out_path: Path, target_bytes: int, rng: random.Random) -> int:
    """Stream synthetic NDJSON HTTP log lines to disk until target_bytes is reached.

    :param out_path: Destination file path for the NDJSON log stream.
    :type out_path: Path
    :param target_bytes: Minimum byte size to write before stopping.
    :type target_bytes: int
    :param rng: Seeded random number generator.
    :type rng: random.Random
    :return: Total number of log lines written.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Zipf-like endpoint weights keep the top-20 ranking clearly separated.
    weights = [1.0 / (i + 1) ** 0.75 for i in range(len(ENDPOINTS))]
    written = 0
    lines = 0

    with out_path.open("w", encoding="utf-8", buffering=1024 * 1024) as f:
        while written < target_bytes:
            ep = rng.choices(ENDPOINTS, weights=weights, k=1)[0]
            status = rng.choice(STATUSES)
            latency_ms = round(rng.uniform(1.0, 850.0), 2)
            resp_bytes = rng.randint(64, 65536)
            sec = lines % 60
            minute = (lines // 60) % 60
            hour = (lines // 3600) % 24
            record = (
                f'{{"ts":"2026-01-15T{hour:02d}:{minute:02d}:{sec:02d}Z",'
                f'"endpoint":"{ep}","status":{status},'
                f'"latency_ms":{latency_ms},"bytes":{resp_bytes},'
                f'"trace_id":"tr-{lines:08x}"}}\n'
            )
            f.write(record)
            written += len(record)
            lines += 1

    return lines


def generate_docs(docs_dir: Path, num_docs: int, rng: random.Random) -> dict[str, int]:
    """Generate Markdown files across subdirectories with injected secret patterns.

    :param docs_dir: Root directory where Markdown files are written.
    :type docs_dir: Path
    :param num_docs: Total number of Markdown files to create.
    :type num_docs: int
    :param rng: Seeded random number generator.
    :type rng: random.Random
    :return: Count of injected secrets keyed by rule name.
    """
    if docs_dir.exists():
        for p in docs_dir.rglob("*.md"):
            p.unlink()
    docs_dir.mkdir(parents=True, exist_ok=True)

    alnum = string.ascii_letters + string.digits
    upper_alnum = string.ascii_uppercase + string.digits
    counts = {"rule_a": 0, "rule_b": 0, "rule_c": 0}

    for idx in range(num_docs):
        subdir = docs_dir / f"section_{idx // DOCS_PER_SUBDIR:02d}"
        subdir.mkdir(parents=True, exist_ok=True)
        doc_path = subdir / f"doc_{idx:04d}.md"

        chunks = [f"# Document {idx:04d}\n\n"]
        # Roughly 5-7 KB per file yields 10-14 MB total across 2,000 files.
        for p_idx in range(18):
            chunks.append(f"## Section {p_idx + 1}\n\n")
            chunks.append(rng.choice(LOREM_PARAGRAPHS))
            chunks.append(" ")
            chunks.append(rng.choice(LOREM_PARAGRAPHS))
            chunks.append("\n\n")

            roll = rng.random()
            if roll < 0.03:
                secret = "AKIA" + _rand_token(rng, upper_alnum, 16)
                chunks.append(f"Example AWS key: `{secret}`\n\n")
                counts["rule_a"] += 1
            elif roll < 0.055:
                secret = "sk-live-" + _rand_token(rng, alnum, 24)
                chunks.append(f"Example API key: `{secret}`\n\n")
                counts["rule_b"] += 1
            elif roll < 0.075:
                secret = "ghp_" + _rand_token(rng, alnum, 36)
                chunks.append(f"Example GitHub token: `{secret}`\n\n")
                counts["rule_c"] += 1

        doc_path.write_text("".join(chunks), encoding="utf-8")

    return counts


def main() -> None:
    """Parse CLI arguments and generate the benchmark datasets."""
    parser = argparse.ArgumentParser(description="Generate deterministic datasets for bloodtest.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--log-mb", type=int, default=100)
    parser.add_argument("--num-docs", type=int, default=NUM_DOCS)
    args = parser.parse_args()

    t0 = time.perf_counter()
    rng = random.Random(SEED)

    logs_path = args.data_dir / "logs.ndjson"
    docs_dir = args.data_dir / "docs"

    print(f"Generating {args.log_mb} MiB of NDJSON logs at {logs_path} (seed={SEED})...")
    n_lines = generate_logs(logs_path, args.log_mb * 1024 * 1024, rng)
    log_size_mb = logs_path.stat().st_size / (1024 * 1024)

    print(f"Generating {args.num_docs} Markdown docs at {docs_dir}...")
    secret_counts = generate_docs(docs_dir, args.num_docs, rng)

    elapsed = time.perf_counter() - t0
    print(
        json.dumps(
            {
                "seed": SEED,
                "logs_lines": n_lines,
                "logs_size_mb": round(log_size_mb, 2),
                "docs_count": args.num_docs,
                "injected_secrets": secret_counts,
                "elapsed_s": round(elapsed, 2),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
