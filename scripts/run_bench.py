#!/usr/bin/env python3
"""Differential parity suite and benchmark harness for bloodtest."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import random
import re
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
EXPECTED_DIR = DATA_DIR / "expected"
RESULTS_DIR = ROOT / "results"
PY_DIR = ROOT / "tasks" / "python"
RUST_DIR = ROOT / "tasks" / "rust"
BLOOD_DIR = ROOT / "tasks" / "blood"

CSV_FIELDS = [
    "timestamp",
    "task",
    "language",
    "tool_version",
    "phase",
    "run_index",
    "wall_ms",
    "peak_rss_mb",
    "artifact_mb",
    "loc",
    "agent_errors_to_pass",
]

AGENT_ERRORS = {
    ("logagg", "python"): 0,
    ("montecarlo", "python"): 0,
    ("textscan", "python"): 0,
    ("edit-check-test", "python"): 0,
    ("logagg", "rust"): 0,
    ("montecarlo", "rust"): 0,
    ("textscan", "rust"): 0,
    ("edit-check-test", "rust"): 0,
    ("logagg", "blood"): 3,
    ("montecarlo", "blood"): 0,
    ("textscan", "blood"): 0,
    ("edit-check-test", "blood"): 0,
}


def now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format.

    :return: ISO-8601 UTC timestamp string.
    """
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def count_loc(paths: list[Path]) -> int:
    """Count non-blank, non-comment lines across source files.

    :param paths: Source file paths to measure.
    :type paths: list[Path]
    :return: Total non-blank, non-comment line count.
    """
    total = 0
    for path in paths:
        for raw in path.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if not s or s.startswith("#") or s.startswith("//"):
                continue
            total += 1
    return total


def tool_versions() -> dict[str, str]:
    """Query exact CLI tool version strings for Python, Rust, and Blood.

    :return: Mapping from language name to version string.
    """
    py_v = subprocess.check_output(
        ["uv", "run", "--directory", str(PY_DIR), "python", "--version"],
        text=True,
    ).strip()
    rust_v = subprocess.check_output(["rustc", "--version"], text=True).strip()
    blood_v = subprocess.check_output(["blood", "--version"], text=True).strip()
    return {"python": py_v, "rust": rust_v, "blood": blood_v}


def run_timed(cmd: list[str], cwd: Path | None = None) -> tuple[float, float, str]:
    """Execute a command under ``/usr/bin/time -v`` and capture wall time and peak RSS.

    :param cmd: Command argument list to execute.
    :type cmd: list[str]
    :param cwd: Optional working directory for the subprocess.
    :type cwd: Path | None
    :return: Tuple of ``(wall_ms, peak_rss_mb, stdout)``.
    """
    env = os.environ.copy()
    if cwd is None:
        cwd = ROOT
    t0 = time.perf_counter()
    proc = subprocess.run(
        ["/usr/bin/time", "-v", *cmd],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    wall_ms = (time.perf_counter() - t0) * 1000.0
    m = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", proc.stderr)
    rss_mb = (int(m.group(1)) / 1024.0) if m else 0.0
    return wall_ms, rss_mb, proc.stdout


def floats_close(a: float, b: float, rel_tol: float = 1e-6) -> bool:
    """Check floating-point equality within relative tolerance.

    :param a: First float value.
    :type a: float
    :param b: Second float value.
    :type b: float
    :param rel_tol: Relative tolerance threshold.
    :type rel_tol: float
    :return: True if values match within tolerance.
    """
    return math.isclose(a, b, rel_tol=rel_tol, abs_tol=1e-9)


def verify_json_parity(task: str, got_raw: str, want_raw: str) -> None:
    """Assert strict JSON output parity between two language outputs.

    :param task: Task identifier (``logagg``, ``montecarlo``, or ``textscan``).
    :type task: str
    :param got_raw: Actual JSON string produced by a language binary.
    :type got_raw: str
    :param want_raw: Reference JSON string.
    :type want_raw: str
    """
    got = json.loads(got_raw)
    want = json.loads(want_raw)
    if task == "montecarlo":
        assert got["trials"] == want["trials"], f"trials mismatch: {got} vs {want}"
        for k in ("mean", "var_95", "tvar_99"):
            assert floats_close(float(got[k]), float(want[k])), f"{k} mismatch: {got} vs {want}"
    else:
        assert got == want, f"{task} mismatch:\nGOT:  {got}\nWANT: {want}"


def task_cmd(task: str, lang: str, arg_val: str, extra: str | None = None) -> list[str]:
    """Build the CLI invocation for a given task and language.

    :param task: Task name.
    :type task: str
    :param lang: Language name.
    :type lang: str
    :param arg_val: Primary argument value (input path, trials, or dir).
    :type arg_val: str
    :param extra: Optional secondary argument (seed for montecarlo).
    :type extra: str | None
    :return: Command argument list.
    """
    if lang == "python":
        base = ["uv", "run", "--no-sync", "--directory", str(PY_DIR), "python", "-m", f"bloodtest_py.{task}"]
    elif lang == "rust":
        base = [str(RUST_DIR / "target" / "release" / task)]
    else:
        base = [str(BLOOD_DIR / task / "target" / task)]

    if task == "logagg":
        return [*base, "--input", arg_val]
    if task == "textscan":
        return [*base, "--dir", arg_val]
    seed = extra if extra is not None else "42"
    return [*base, "--trials", arg_val, "--seed", seed]


def run_differential_tests() -> int:
    """Run 105 randomized and adversarial parity tests across Python, Rust, and Blood.

    :return: Total number of differential test cases passed.
    """
    total_cases = 0
    with tempfile.TemporaryDirectory(prefix="bloodtest_diff_") as tmp:
        tmp_dir = Path(tmp)

        # 35 logagg cases (10 adversarial + 25 randomized)
        log_cases: list[str] = [
            "",
            "\n\n",
            json.dumps({"endpoint": "/a", "status": 399}) + "\n",
            json.dumps({"endpoint": "/a", "status": 400}) + "\n",
            "\n".join([
                json.dumps({"endpoint": "/z", "status": 500}),
                json.dumps({"endpoint": "/a", "status": 500}),
                json.dumps({"endpoint": "/m", "status": 404}),
            ]) + "\n",
            json.dumps({"status": 503, "extra": {"nested": [1, {"k": "v"}]}, "endpoint": '/q"x\\y'}) + "\n",
            "   " + json.dumps({"endpoint": "/ws", "status": 429}) + "   \n",
            "\n".join(json.dumps({"endpoint": f"/ep/{i:02d}", "status": 500}) for i in range(25)) + "\n",
            "\n".join(json.dumps({"endpoint": "/dup", "status": 200}) for _ in range(20)) + "\n",
            json.dumps({"endpoint": "/last", "status": 401}),  # no trailing newline
        ]
        rng_log = random.Random(100)
        for _ in range(25):
            rows = []
            for _ in range(rng_log.randint(1, 80)):
                st = rng_log.choice([200, 204, 304, 399, 400, 401, 404, 429, 500, 503])
                ep = f"/r/{rng_log.randint(0, 24)}"
                rows.append(json.dumps({"endpoint": ep, "status": st, "n": rng_log.randint(0, 999)}))
            log_cases.append("\n".join(rows) + "\n")

        for idx, content in enumerate(log_cases):
            p = tmp_dir / f"log_{idx}.ndjson"
            p.write_text(content, encoding="utf-8")
            ref = subprocess.check_output(task_cmd("logagg", "python", str(p)), text=True)
            for lang in ("rust", "blood"):
                got = subprocess.check_output(task_cmd("logagg", lang, str(p)), text=True)
                verify_json_parity("logagg", got, ref)
            total_cases += 1

        # 35 montecarlo cases (5 boundary/small + 30 random seeds)
        mc_cases = [(0, 42), (1, 42), (10, 7), (100, 99), (1000, 42)]
        mc_cases.extend((500 + i * 37, i) for i in range(30))
        for trials, seed in mc_cases:
            ref = subprocess.check_output(task_cmd("montecarlo", "python", str(trials), str(seed)), text=True)
            for lang in ("rust", "blood"):
                got = subprocess.check_output(task_cmd("montecarlo", lang, str(trials), str(seed)), text=True)
                verify_json_parity("montecarlo", got, ref)
            total_cases += 1

        # 35 textscan cases (5 adversarial + 30 randomized trees)
        rng_doc = random.Random(200)
        for idx in range(35):
            d = tmp_dir / f"docs_{idx}"
            d.mkdir(parents=True, exist_ok=True)
            if idx == 0:
                pass  # empty directory
            elif idx == 1:
                (d / "empty.md").write_text("", encoding="utf-8")
            elif idx == 2:
                (d / "ignore.txt").write_text("AKIA0123456789ABCDEF\n", encoding="utf-8")
            elif idx == 3:
                (d / "near.md").write_text("AKIA123 sk-live-short ghp_short\n", encoding="utf-8")
            elif idx == 4:
                (d / "adjacent.md").write_text(
                    "AKIA0123456789ABCDEFsk-live-abcdefghijklmnop12345678ghp_0123456789abcdefghijklmnopqrstuvwxyz\n",
                    encoding="utf-8",
                )
            else:
                for sub_i in range(rng_doc.randint(1, 3)):
                    sub = d / f"sub_{sub_i}"
                    sub.mkdir(exist_ok=True)
                    for f_i in range(rng_doc.randint(1, 4)):
                        lines = []
                        for _ in range(rng_doc.randint(1, 8)):
                            r = rng_doc.random()
                            if r < 0.25:
                                lines.append("AKIA0123456789ABCDEF")
                            elif r < 0.5:
                                lines.append("sk-live-abcdefghijklmnop12345678")
                            elif r < 0.75:
                                lines.append("ghp_0123456789abcdefghijklmnopqrstuvwxyz")
                            else:
                                lines.append("plain markdown text")
                        (sub / f"f_{f_i}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

            ref = subprocess.check_output(task_cmd("textscan", "python", str(d)), text=True)
            for lang in ("rust", "blood"):
                got = subprocess.check_output(task_cmd("textscan", lang, str(d)), text=True)
                verify_json_parity("textscan", got, ref)
            total_cases += 1

    return total_cases


def dir_size_mb(path: Path) -> float:
    """Compute recursive directory size in MiB.

    :param path: Directory path to measure.
    :type path: Path
    :return: Size in MiB.
    """
    total = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return total / (1024.0 * 1024.0)


def measure_t4_loop(versions: dict[str, str], rows: list[dict[str, object]]) -> None:
    """Measure cold build, incremental check, and test re-run after a 1-line edit in logagg.

    :param versions: Language tool version strings.
    :type versions: dict[str, str]
    :param rows: Output list to append CSV row dictionaries to.
    :type rows: list[dict[str, object]]
    """
    # Cold builds
    py_venv = PY_DIR / ".venv"
    py_art = round(dir_size_mb(py_venv), 3) if py_venv.exists() else 0.0
    py_loc = count_loc([PY_DIR / "bloodtest_py" / "logagg.py"])
    rust_loc = count_loc([RUST_DIR / "src" / "bin" / "logagg.rs"])
    blood_loc = count_loc([BLOOD_DIR / "logagg" / "src" / "main.blood"])

    rust_art = round((RUST_DIR / "target" / "release" / "logagg").stat().st_size / (1024.0 * 1024.0), 3)
    blood_art = round((BLOOD_DIR / "logagg" / "target" / "logagg").stat().st_size / (1024.0 * 1024.0), 3)

    # Cold build Rust (clean logagg target artifact) and Blood (fresh -o target)
    subprocess.run(["cargo", "clean", "-p", "bloodtest-rust"], cwd=RUST_DIR, check=True, capture_output=True)
    w_rc, r_rc, _ = run_timed(["cargo", "build", "--release", "--locked", "--bin", "logagg"], cwd=RUST_DIR)
    rows.append({
        "timestamp": now_iso(), "task": "edit-check-test", "language": "rust",
        "tool_version": versions["rust"], "phase": "cold_build", "run_index": "1",
        "wall_ms": round(w_rc, 2), "peak_rss_mb": round(r_rc, 2),
        "artifact_mb": rust_art, "loc": rust_loc, "agent_errors_to_pass": 0,
    })

    cold_blood_bin = BLOOD_DIR / "logagg" / "target" / "logagg_cold"
    if cold_blood_bin.exists():
        cold_blood_bin.unlink()
    w_bc, r_bc, _ = run_timed(
        ["blood", "build", "--release", "-o", str(cold_blood_bin)],
        cwd=BLOOD_DIR / "logagg",
    )
    rows.append({
        "timestamp": now_iso(), "task": "edit-check-test", "language": "blood",
        "tool_version": versions["blood"], "phase": "cold_build", "run_index": "1",
        "wall_ms": round(w_bc, 2), "peak_rss_mb": round(r_bc, 2),
        "artifact_mb": blood_art, "loc": blood_loc, "agent_errors_to_pass": 0,
    })

    w_pc, r_pc, _ = run_timed(
        ["uv", "run", "--no-sync", "--directory", str(PY_DIR), "python", "-m", "py_compile", "bloodtest_py/logagg.py"],
    )
    rows.append({
        "timestamp": now_iso(), "task": "edit-check-test", "language": "python",
        "tool_version": versions["python"], "phase": "cold_build", "run_index": "1",
        "wall_ms": round(w_pc, 2), "peak_rss_mb": round(r_pc, 2),
        "artifact_mb": py_art, "loc": py_loc, "agent_errors_to_pass": 0,
    })

    # Apply deterministic 1-line edit in each logagg implementation, measure check + test, then revert.
    edits = [
        (
            PY_DIR / "bloodtest_py" / "logagg.py",
            "if int(record[\"status\"]) >= 400:",
            "if int(record[\"status\"]) >= 401:",
        ),
        (
            RUST_DIR / "src" / "bin" / "logagg.rs",
            "if status >= 400 {",
            "if status >= 401 {",
        ),
        (
            BLOOD_DIR / "logagg" / "src" / "main.blood",
            "if status >= 400 {",
            "if status >= 401 {",
        ),
    ]

    originals = {p: p.read_text(encoding="utf-8") for p, _, _ in edits}
    try:
        for p, old, new in edits:
            text = originals[p]
            assert old in text, f"expected pattern not found in {p}"
            p.write_text(text.replace(old, new, 1), encoding="utf-8")

        # Incremental check
        w_pi, r_pi, _ = run_timed(["uv", "run", "--no-sync", "--directory", str(PY_DIR), "ruff", "check", "."])
        rows.append({
            "timestamp": now_iso(), "task": "edit-check-test", "language": "python",
            "tool_version": versions["python"], "phase": "incremental_check", "run_index": "1",
            "wall_ms": round(w_pi, 2), "peak_rss_mb": round(r_pi, 2),
            "artifact_mb": py_art, "loc": py_loc, "agent_errors_to_pass": 0,
        })

        w_ri, r_ri, _ = run_timed(["cargo", "check", "--locked", "--bin", "logagg"], cwd=RUST_DIR)
        rows.append({
            "timestamp": now_iso(), "task": "edit-check-test", "language": "rust",
            "tool_version": versions["rust"], "phase": "incremental_check", "run_index": "1",
            "wall_ms": round(w_ri, 2), "peak_rss_mb": round(r_ri, 2),
            "artifact_mb": rust_art, "loc": rust_loc, "agent_errors_to_pass": 0,
        })

        w_bi, r_bi, _ = run_timed(["blood", "check"], cwd=BLOOD_DIR / "logagg")
        rows.append({
            "timestamp": now_iso(), "task": "edit-check-test", "language": "blood",
            "tool_version": versions["blood"], "phase": "incremental_check", "run_index": "1",
            "wall_ms": round(w_bi, 2), "peak_rss_mb": round(r_bi, 2),
            "artifact_mb": blood_art, "loc": blood_loc, "agent_errors_to_pass": 0,
        })

        # Revert before test_run so unit tests pass
        for p, orig in originals.items():
            p.write_text(orig, encoding="utf-8")

        w_pt, r_pt, _ = run_timed(["uv", "run", "--no-sync", "--directory", str(PY_DIR), "pytest", "-q"])
        rows.append({
            "timestamp": now_iso(), "task": "edit-check-test", "language": "python",
            "tool_version": versions["python"], "phase": "test_run", "run_index": "1",
            "wall_ms": round(w_pt, 2), "peak_rss_mb": round(r_pt, 2),
            "artifact_mb": py_art, "loc": py_loc, "agent_errors_to_pass": 0,
        })

        w_rt, r_rt, _ = run_timed(["cargo", "test", "--locked", "--bin", "logagg"], cwd=RUST_DIR)
        rows.append({
            "timestamp": now_iso(), "task": "edit-check-test", "language": "rust",
            "tool_version": versions["rust"], "phase": "test_run", "run_index": "1",
            "wall_ms": round(w_rt, 2), "peak_rss_mb": round(r_rt, 2),
            "artifact_mb": rust_art, "loc": rust_loc, "agent_errors_to_pass": 0,
        })

        w_bt, r_bt, _ = run_timed(["blood", "test"], cwd=BLOOD_DIR / "logagg")
        rows.append({
            "timestamp": now_iso(), "task": "edit-check-test", "language": "blood",
            "tool_version": versions["blood"], "phase": "test_run", "run_index": "1",
            "wall_ms": round(w_bt, 2), "peak_rss_mb": round(r_bt, 2),
            "artifact_mb": blood_art, "loc": blood_loc, "agent_errors_to_pass": 0,
        })
    finally:
        for p, orig in originals.items():
            p.write_text(orig, encoding="utf-8")
        # Rebuild release binaries cleanly after cargo clean
        subprocess.run(["cargo", "build", "--release", "--locked"], cwd=RUST_DIR, check=True, capture_output=True)


def write_summary(rows: list[dict[str, object]], diff_cases: int) -> None:
    """Generate ``results/summary.md`` from collected benchmark rows.

    :param rows: All benchmark measurement rows.
    :type rows: list[dict[str, object]]
    :param diff_cases: Number of differential parity cases passed.
    :type diff_cases: int
    """
    lines = [
        "# bloodtest benchmark summary",
        "",
        f"Differential parity suite: {diff_cases}/{diff_cases} cases passed across Python, Rust, and Blood.",
        "",
        "## Execution benchmarks (1 warmup + 5 timed runs)",
        "",
        "| Task | Language | Median (ms) | Min-Max (ms) | Speedup vs Python | Peak RSS (MB) | Artifact (MB) | LOC | Agent errors |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for task in ("logagg", "montecarlo", "textscan"):
        py_rows = [r for r in rows if r["task"] == task and r["language"] == "python" and r["phase"] == "exec_run" and r["run_index"] != "warmup"]
        py_med = statistics.median(float(r["wall_ms"]) for r in py_rows)
        for lang in ("python", "rust", "blood"):
            timed = [r for r in rows if r["task"] == task and r["language"] == lang and r["phase"] == "exec_run" and r["run_index"] != "warmup"]
            walls = [float(r["wall_ms"]) for r in timed]
            rss_vals = [float(r["peak_rss_mb"]) for r in timed]
            med = statistics.median(walls)
            speedup = py_med / med if med > 0 else 0.0
            sample = timed[0]
            lines.append(
                f"| `{task}` | {lang} | {med:.1f} | {min(walls):.1f}-{max(walls):.1f} | "
                f"{speedup:.1f}x | {max(rss_vals):.2f} | {float(sample['artifact_mb']):.2f} | "
                f"{sample['loc']} | {sample['agent_errors_to_pass']} |"
            )

    lines.extend([
        "",
        "## T4 edit-check-test loop (`logagg`)",
        "",
        "| Language | Cold build (ms) | Incremental check (ms) | Test re-run (ms) |",
        "| --- | ---: | ---: | ---: |",
    ])
    for lang in ("python", "rust", "blood"):
        t4 = {r["phase"]: float(r["wall_ms"]) for r in rows if r["task"] == "edit-check-test" and r["language"] == lang}
        lines.append(
            f"| {lang} | {t4.get('cold_build', 0.0):.1f} | {t4.get('incremental_check', 0.0):.1f} | {t4.get('test_run', 0.0):.1f} |"
        )

    lines.append("")
    (RESULTS_DIR / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    """Run differential parity tests, execute benchmarks, and write CSV/Markdown reports."""
    parser = argparse.ArgumentParser(description="Run bloodtest differential tests and benchmarks.")
    parser.add_argument("--skip-diff", action="store_true", help="Skip the 105-case differential suite.")
    args = parser.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    versions = tool_versions()

    diff_cases = 0
    if not args.skip_diff:
        print("Running 105-case cross-language differential parity suite...")
        diff_cases = run_differential_tests()
        print(f"Differential parity suite passed: {diff_cases}/{diff_cases} cases.")

    py_venv = PY_DIR / ".venv"
    py_art = round(dir_size_mb(py_venv), 3) if py_venv.exists() else 0.0

    task_specs = [
        ("logagg", str(DATA_DIR / "logs.ndjson"), None, EXPECTED_DIR / "logagg.json"),
        ("montecarlo", "5000000", "42", EXPECTED_DIR / "montecarlo.json"),
        ("textscan", str(DATA_DIR / "docs"), None, EXPECTED_DIR / "textscan.json"),
    ]

    rows: list[dict[str, object]] = []
    for task, arg_val, extra, expected_path in task_specs:
        expected_raw = expected_path.read_text(encoding="utf-8")
        for lang in ("python", "rust", "blood"):
            if lang == "python":
                src_files = [PY_DIR / "bloodtest_py" / f"{task}.py"]
                art_mb = py_art
            elif lang == "rust":
                src_files = [RUST_DIR / "src" / "bin" / f"{task}.rs"]
                art_mb = round((RUST_DIR / "target" / "release" / task).stat().st_size / (1024.0 * 1024.0), 3)
            else:
                src_files = [BLOOD_DIR / task / "src" / "main.blood"]
                art_mb = round((BLOOD_DIR / task / "target" / task).stat().st_size / (1024.0 * 1024.0), 3)

            loc = count_loc(src_files)
            cmd = task_cmd(task, lang, arg_val, extra)

            for run_idx in ("warmup", "1", "2", "3", "4", "5"):
                print(f"Running {task} [{lang}] ({run_idx})...")
                wall_ms, rss_mb, stdout = run_timed(cmd)
                verify_json_parity(task, stdout, expected_raw)
                rows.append({
                    "timestamp": now_iso(),
                    "task": task,
                    "language": lang,
                    "tool_version": versions[lang],
                    "phase": "exec_run",
                    "run_index": run_idx,
                    "wall_ms": round(wall_ms, 2),
                    "peak_rss_mb": round(rss_mb, 2),
                    "artifact_mb": art_mb,
                    "loc": loc,
                    "agent_errors_to_pass": AGENT_ERRORS[(task, lang)],
                })

    print("Measuring T4 edit-check-test loop...")
    measure_t4_loop(versions, rows)

    raw_csv = RESULTS_DIR / "raw.csv"
    with raw_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    write_summary(rows, diff_cases)
    print(f"Wrote {raw_csv} and {RESULTS_DIR / 'summary.md'}.")


if __name__ == "__main__":
    main()
