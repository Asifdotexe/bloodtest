#!/usr/bin/env python3
"""Generate publication-ready PNG charts from results/raw.csv for the blog post."""

from __future__ import annotations

import argparse
import csv
import statistics
from pathlib import Path

import matplotlib.pyplot as plt

LANG_ORDER = ["python", "rust", "blood"]
LANG_LABELS = {"python": "Python 3.14", "rust": "Rust 1.101", "blood": "Blood 0.0.26"}
LANG_COLORS = {"python": "#3776AB", "rust": "#CE422B", "blood": "#7B2CBF"}


def load_rows(csv_path: Path) -> list[dict[str, str]]:
    """Load raw benchmark rows from a CSV file.

    :param csv_path: Path to ``results/raw.csv``.
    :type csv_path: Path
    :return: List of row dictionaries.
    """
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def plot_runtime(rows: list[dict[str, str]], out_path: Path) -> None:
    """Create a 3-panel bar chart of median wall time (with min-max range) per task.

    :param rows: Parsed rows from ``results/raw.csv``.
    :type rows: list[dict[str, str]]
    :param out_path: Destination PNG file path.
    :type out_path: Path
    """
    tasks = ["logagg", "montecarlo", "textscan"]
    titles = {
        "logagg": "logagg (100.7 MiB NDJSON)",
        "montecarlo": "montecarlo (5M SplitMix64 trials)",
        "textscan": "textscan (2,000 Markdown files)",
    }

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.8), dpi=300)
    fig.suptitle(
        "Execution Wall Time by Task (Median of 5 Runs, Min-Max Whiskers)",
        fontsize=13,
        fontweight="bold",
        y=0.97,
    )
    fig.text(
        0.5,
        0.905,
        "Lower is better  |  Rust and Blood tie on streaming I/O; Rust leads 3.1x over Blood on CPU-bound Monte Carlo",
        ha="center",
        fontsize=9.5,
        color="#444444",
    )

    for ax, task in zip(axes, tasks, strict=True):
        py_vals = [
            float(r["wall_ms"])
            for r in rows
            if r["task"] == task and r["language"] == "python" and r["phase"] == "exec_run" and r["run_index"] != "warmup"
        ]
        py_med = statistics.median(py_vals)

        medians = []
        err_low = []
        err_high = []
        speedups = []
        for lang in LANG_ORDER:
            vals = [
                float(r["wall_ms"])
                for r in rows
                if r["task"] == task and r["language"] == lang and r["phase"] == "exec_run" and r["run_index"] != "warmup"
            ]
            med = statistics.median(vals)
            medians.append(med)
            err_low.append(med - min(vals))
            err_high.append(max(vals) - med)
            speedups.append(py_med / med)

        x = range(len(LANG_ORDER))
        bars = ax.bar(
            x,
            medians,
            color=[LANG_COLORS[l] for l in LANG_ORDER],
            width=0.58,
            edgecolor="#222222",
            linewidth=0.6,
            zorder=3,
        )
        ax.errorbar(
            x,
            medians,
            yerr=[err_low, err_high],
            fmt="none",
            ecolor="#111111",
            elinewidth=1.2,
            capsize=4,
            zorder=4,
        )

        ax.set_title(titles[task], fontsize=10.5, pad=10)
        ax.set_xticks(list(x), [LANG_LABELS[l] for l in LANG_ORDER], fontsize=9)
        ax.set_ylabel("Wall time (ms)" if task == "logagg" else "", fontsize=9.5)
        ax.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        top_pad = max(m + eh for m, eh in zip(medians, err_high, strict=True)) * 1.18
        ax.set_ylim(0, top_pad)

        for idx, (bar, med, spd) in enumerate(zip(bars, medians, speedups, strict=True)):
            label = f"{med:.0f} ms" if idx == 0 else f"{med:.0f} ms\n({spd:.1f}x)"
            y_pos = med + err_high[idx] + top_pad * 0.02
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                y_pos,
                label,
                ha="center",
                va="bottom",
                fontsize=8.2,
                fontweight="bold" if idx > 0 else "normal",
            )

    fig.tight_layout(rect=[0, 0, 1, 0.87])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_memory_and_artifact(rows: list[dict[str, str]], out_path: Path) -> None:
    """Create a 2-panel chart comparing peak RSS memory and artifact size.

    :param rows: Parsed rows from ``results/raw.csv``.
    :type rows: list[dict[str, str]]
    :param out_path: Destination PNG file path.
    :type out_path: Path
    """
    tasks = ["logagg", "montecarlo", "textscan"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.8), dpi=300, gridspec_kw={"width_ratios": [1.4, 1.0]})
    fig.suptitle("Memory Discipline and Footprint", fontsize=13, fontweight="bold", y=0.97)
    fig.text(
        0.5,
        0.905,
        "Lower is better  |  Both Rust and Blood stay under the 16 MB RSS budget with ~0.3 MB binaries",
        ha="center",
        fontsize=9.5,
        color="#444444",
    )

    width = 0.25
    x = list(range(len(tasks)))
    for i, lang in enumerate(LANG_ORDER):
        rss_vals = []
        for task in tasks:
            vals = [
                float(r["peak_rss_mb"])
                for r in rows
                if r["task"] == task and r["language"] == lang and r["phase"] == "exec_run" and r["run_index"] != "warmup"
            ]
            rss_vals.append(max(vals))
        offsets = [pos + (i - 1) * width for pos in x]
        bars = ax1.bar(
            offsets,
            rss_vals,
            width=width,
            label=LANG_LABELS[lang],
            color=LANG_COLORS[lang],
            edgecolor="#222222",
            linewidth=0.6,
            zorder=3,
        )
        for bar, val in zip(bars, rss_vals, strict=True):
            ax1.text(
                bar.get_x() + bar.get_width() / 2.0,
                val + 0.8,
                f"{val:.1f}",
                ha="center",
                va="bottom",
                fontsize=7.8,
            )

    ax1.axhline(16.0, color="#D90429", linestyle="--", linewidth=1.2, zorder=4, label="16 MB RSS budget")
    ax1.set_title("Peak RSS Memory (Max Across Timed Runs)", fontsize=10.5, pad=10)
    ax1.set_xticks(x, tasks, fontsize=9.5)
    ax1.set_ylabel("Peak RSS (MB)", fontsize=9.5)
    ax1.set_ylim(0, 56)
    ax1.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(fontsize=8.2, frameon=False, loc="upper right")

    # Right panel: binary / venv size (logagg representative, plus montecarlo/textscan note)
    art_vals = []
    for lang in LANG_ORDER:
        val = next(
            float(r["artifact_mb"])
            for r in rows
            if r["task"] == "logagg" and r["language"] == lang and r["phase"] == "exec_run"
        )
        art_vals.append(val)

    x2 = list(range(len(LANG_ORDER)))
    bars2 = ax2.bar(
        x2,
        art_vals,
        color=[LANG_COLORS[l] for l in LANG_ORDER],
        width=0.52,
        edgecolor="#222222",
        linewidth=0.6,
        zorder=3,
    )
    ax2.set_title("Artifact Size (logagg Binary vs Python .venv)", fontsize=10.5, pad=10)
    ax2.set_xticks(x2, [LANG_LABELS[l] for l in LANG_ORDER], fontsize=9)
    ax2.set_ylabel("Size (MB)", fontsize=9.5)
    ax2.set_ylim(0, 64)
    ax2.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    for bar, val in zip(bars2, art_vals, strict=True):
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + 1.0,
            f"{val:.2f} MB",
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight="bold",
        )

    fig.tight_layout(rect=[0, 0, 1, 0.87])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_t4_loop(rows: list[dict[str, str]], out_path: Path) -> None:
    """Create a grouped bar chart for the T4 edit-check-test developer loop.

    :param rows: Parsed rows from ``results/raw.csv``.
    :type rows: list[dict[str, str]]
    :param out_path: Destination PNG file path.
    :type out_path: Path
    """
    phases = ["cold_build", "incremental_check", "test_run"]
    phase_labels = ["Cold build / compile", "Incremental check\n(ruff / cargo / blood)", "Test re-run\n(pytest / cargo / blood)"]

    fig, ax = plt.subplots(figsize=(9.5, 4.9), dpi=300)
    fig.suptitle("T4 Developer Feedback Loop on logagg (1-Line Edit)", fontsize=13, fontweight="bold", y=0.97)
    fig.text(
        0.5,
        0.905,
        "Lower is better  |  blood check is 6.4x slower than cargo check, while blood test beats pytest",
        ha="center",
        fontsize=9.5,
        color="#444444",
    )

    width = 0.25
    x = list(range(len(phases)))
    for i, lang in enumerate(LANG_ORDER):
        vals = []
        for phase in phases:
            val = next(
                float(r["wall_ms"])
                for r in rows
                if r["task"] == "edit-check-test" and r["language"] == lang and r["phase"] == phase
            )
            vals.append(val)
        offsets = [pos + (i - 1) * width for pos in x]
        bars = ax.bar(
            offsets,
            vals,
            width=width,
            label=LANG_LABELS[lang],
            color=LANG_COLORS[lang],
            edgecolor="#222222",
            linewidth=0.6,
            zorder=3,
        )
        for bar, val in zip(bars, vals, strict=True):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                val + 100,
                f"{val:.0f}",
                ha="center",
                va="bottom",
                fontsize=8.2,
            )

    ax.set_xticks(x, phase_labels, fontsize=9.5)
    ax.set_ylabel("Wall time (ms)", fontsize=9.5)
    ax.set_ylim(0, 6600)
    ax.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(fontsize=9, frameon=False, loc="upper left")

    fig.tight_layout(rect=[0, 0, 1, 0.87])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def main() -> None:
    """Load raw benchmark CSV and generate all blog charts."""
    parser = argparse.ArgumentParser(description="Generate bloodtest visualization PNGs.")
    parser.add_argument("--csv", type=Path, default=Path("results/raw.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("results/charts"))
    args = parser.parse_args()

    rows = load_rows(args.csv)
    plot_runtime(rows, args.out_dir / "runtime_comparison.png")
    plot_memory_and_artifact(rows, args.out_dir / "memory_and_binary.png")
    plot_t4_loop(rows, args.out_dir / "t4_edit_check_test.png")
    print(f"Generated charts in {args.out_dir}")


if __name__ == "__main__":
    main()
