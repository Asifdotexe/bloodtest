"""Unit and property-style tests for Python reference implementations."""

from __future__ import annotations

import json
import random
from pathlib import Path

from bloodtest_py.logagg import run_logagg
from bloodtest_py.montecarlo import run_montecarlo
from bloodtest_py.textscan import run_textscan


def test_logagg_boundaries_and_tiebreak(tmp_path: Path) -> None:
    """Verify status >= 400 filtering, tie-break sorting, and escaped strings.

    :param tmp_path: Temporary directory provided by pytest.
    :type tmp_path: Path
    """
    log_file = tmp_path / "logs.ndjson"
    lines = [
        json.dumps({"endpoint": "/b", "status": 399}),
        json.dumps({"endpoint": "/b", "status": 400}),
        json.dumps({"endpoint": "/a", "status": 500}),
        "",
        json.dumps({"endpoint": '/c"q', "status": 404, "extra": {"nested": [1, 2]}}),
    ]
    log_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = run_logagg(log_file)
    assert res["total_errors"] == 3
    assert res["top_endpoints"] == [
        {"endpoint": "/a", "count": 1},
        {"endpoint": "/b", "count": 1},
        {"endpoint": '/c"q', "count": 1},
    ]


def test_montecarlo_zero_and_seeded() -> None:
    """Verify zero-trial handling, seed determinism, and quantile ordering."""
    assert run_montecarlo(0, 42) == {"trials": 0, "mean": 0.0, "var_95": 0.0, "tvar_99": 0.0}
    r1 = run_montecarlo(1000, 42)
    r2 = run_montecarlo(1000, 42)
    assert r1 == r2
    assert r1["trials"] == 1000
    assert r1["tvar_99"] >= r1["var_95"] >= r1["mean"] >= 0.0


def test_textscan_nested_dirs(tmp_path: Path) -> None:
    """Verify recursive Markdown scanning and non-Markdown file exclusion.

    :param tmp_path: Temporary directory provided by pytest.
    :type tmp_path: Path
    """
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    (sub / "one.md").write_text(
        "AKIA0123456789ABCDEF sk-live-abcdefghijklmnop12345678 ghp_0123456789abcdefghijklmnopqrstuvwxyz\n",
        encoding="utf-8",
    )
    (sub / "ignore.txt").write_text("AKIA0123456789ABCDEF\n", encoding="utf-8")
    res = run_textscan(tmp_path)
    assert res == {
        "files_scanned": 1,
        "matches": {"rule_a": 1, "rule_b": 1, "rule_c": 1},
    }


def test_random_logagg_properties(tmp_path: Path) -> None:
    """Check total error count parity across randomized NDJSON inputs.

    :param tmp_path: Temporary directory provided by pytest.
    :type tmp_path: Path
    """
    rng = random.Random(123)
    for case_idx in range(10):
        p = tmp_path / f"case_{case_idx}.ndjson"
        expected_total = 0
        rows = []
        for _ in range(50):
            st = rng.choice([200, 399, 400, 404, 500])
            ep = f"/ep/{rng.randint(0, 5)}"
            if st >= 400:
                expected_total += 1
            rows.append(json.dumps({"endpoint": ep, "status": st}))
        p.write_text("\n".join(rows) + "\n", encoding="utf-8")
        res = run_logagg(p)
        assert res["total_errors"] == expected_total
