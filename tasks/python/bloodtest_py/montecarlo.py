#!/usr/bin/env python3
"""T2 montecarlo: seeded SplitMix64 cyber-loss frequency and severity simulation."""

from __future__ import annotations

import argparse
import json

MASK64 = 0xFFFFFFFFFFFFFFFF
INV_2_53 = 1.0 / (1 << 53)


class SplitMix64:
    """Deterministic 64-bit SplitMix64 pseudo-random number generator."""

    def __init__(self, seed: int) -> None:
        """Initialize the generator state from a 64-bit integer seed.

        :param seed: Initial seed value.
        :type seed: int
        """
        self.state = seed & MASK64

    def next_u64(self) -> int:
        """Advance state and return the next 64-bit unsigned integer.

        :return: Next pseudo-random 64-bit integer.
        """
        self.state = (self.state + 0x9E3779B97F4A7C15) & MASK64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        return (z ^ (z >> 31)) & MASK64

    def next_f64(self) -> float:
        """Return a uniform float in [0.0, 1.0) using 53 bits of precision.

        :return: Uniform random float in [0.0, 1.0).
        """
        return (self.next_u64() >> 11) * INV_2_53


def run_montecarlo(trials: int, seed: int) -> dict[str, object]:
    """Run a seeded cyber-loss Monte Carlo simulation.

    :param trials: Number of simulation trials to execute.
    :type trials: int
    :param seed: Initial PRNG seed.
    :type seed: int
    :return: Dictionary with ``trials``, ``mean``, ``var_95``, and ``tvar_99``.
    """
    if trials <= 0:
        return {"trials": 0, "mean": 0.0, "var_95": 0.0, "tvar_99": 0.0}

    rng = SplitMix64(seed)
    non_zero_losses: list[float] = []
    zero_count = 0
    total_sum = 0.0

    for _ in range(trials):
        u1 = rng.next_f64()
        if u1 < 0.15:
            events = 1 + int(u1 / 0.05)
            loss = 0.0
            for _ in range(events):
                u2 = rng.next_f64()
                loss += 1000.0 / (1.0 - 0.98 * u2)
            non_zero_losses.append(loss)
            total_sum += loss
        else:
            zero_count += 1

    non_zero_losses.sort()
    mean = total_sum / trials

    idx_95 = (95 * trials) // 100
    var_95 = 0.0 if idx_95 < zero_count else non_zero_losses[idx_95 - zero_count]

    idx_99 = (99 * trials) // 100
    tail_count = trials - idx_99
    start_nz = max(0, idx_99 - zero_count)
    tail_sum = sum(non_zero_losses[start_nz:])
    tvar_99 = tail_sum / tail_count if tail_count > 0 else 0.0

    return {
        "trials": trials,
        "mean": round(mean, 6),
        "var_95": round(var_95, 6),
        "tvar_99": round(tvar_99, 6),
    }


def main() -> None:
    """Parse CLI arguments and print simulation summary statistics as JSON."""
    parser = argparse.ArgumentParser(description="Run seeded SplitMix64 cyber-loss Monte Carlo.")
    parser.add_argument("--trials", type=int, default=5_000_000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    result = run_montecarlo(args.trials, args.seed)
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
