#!/usr/bin/env python3
"""T3 textscan: recursively scan Markdown files for three fixed secret patterns."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

RULE_A = re.compile(r"AKIA[0-9A-Z]{16}")
RULE_B = re.compile(r"sk-live-[a-zA-Z0-9]{24}")
RULE_C = re.compile(r"ghp_[a-zA-Z0-9]{36}")


def run_textscan(root_dir: Path) -> dict[str, object]:
    """Recursively scan Markdown files under root_dir for secret patterns.

    :param root_dir: Root directory to traverse for ``.md`` files.
    :type root_dir: Path
    :return: Dictionary containing ``files_scanned`` and per-rule match counts.
    """
    files_scanned = 0
    count_a = 0
    count_b = 0
    count_c = 0

    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames.sort()
        filenames.sort()
        for name in filenames:
            if not name.endswith(".md"):
                continue
            files_scanned += 1
            file_path = Path(dirpath) / name
            with file_path.open("r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    count_a += len(RULE_A.findall(line))
                    count_b += len(RULE_B.findall(line))
                    count_c += len(RULE_C.findall(line))

    return {
        "files_scanned": files_scanned,
        "matches": {
            "rule_a": count_a,
            "rule_b": count_b,
            "rule_c": count_c,
        },
    }


def main() -> None:
    """Parse CLI arguments and print secret scan results as JSON."""
    parser = argparse.ArgumentParser(description="Scan Markdown directory for secret patterns.")
    parser.add_argument("--dir", type=Path, required=True, help="Root directory to scan")
    args = parser.parse_args()
    result = run_textscan(args.dir)
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
