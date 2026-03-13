from __future__ import annotations

import argparse

from .benchmarks import run_sampling_benchmark
from .desktop import run_desktop_shell


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quantum orbital visualizer")
    parser.add_argument(
        "--benchmark",
        action="store_true",
        help="Run the headless sampling benchmark instead of opening the desktop app.",
    )
    parser.add_argument(
        "--auto-quit-ms",
        type=int,
        default=None,
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args(argv)

    if args.benchmark:
        return run_sampling_benchmark()
    return run_desktop_shell(auto_quit_ms=args.auto_quit_ms)
