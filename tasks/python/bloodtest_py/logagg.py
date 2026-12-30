#!/usr/bin/env python3
"""T1 logagg: stream NDJSON logs, filter status >= 400, and return the top 20 endpoints."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def run_logagg(input_path: Path) -> dict[str, object]:
    """Aggregate HTTP error counts from an NDJSON log file.

    :param input_path: Path to the NDJSON log file.
    :type input_path: Path
    :return: Dictionary containing ``total_errors`` and ``top_endpoints``.
    """
    total_errors = 0
    counts: Counter[str] = Counter()

    with input_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            if int(record["status"]) >= 400:
                total_errors += 1
                counts[str(record["endpoint"])] += 1

    top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:20]
    return {
        "total_errors": total_errors,
        "top_endpoints": [{"endpoint": ep, "count": cnt} for ep, cnt in top],
    }


def main() -> None:
    """Parse CLI arguments and print aggregated error counts as JSON."""
    parser = argparse.ArgumentParser(description="Aggregate HTTP >=400 errors from NDJSON logs.")
    parser.add_argument("--input", type=Path, required=True, help="Path to logs.ndjson")
    args = parser.parse_args()
    result = run_logagg(args.input)
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
