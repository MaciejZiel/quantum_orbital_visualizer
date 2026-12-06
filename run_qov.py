"""Run the app from a checkout without installing it.

Starts the app in a child process per Qt platform plugin (wayland, then xcb) and moves on
only when the plugin itself fails to start, which Qt reports by aborting.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
BOOTSTRAP_FLAG = "QOV_BOOTSTRAPPED"


def _child_environment(platform_name: str) -> dict[str, str]:
    env = os.environ.copy()
    env[BOOTSTRAP_FLAG] = "1"
    env["QT_QPA_PLATFORM"] = platform_name
    return env


def _candidate_platforms() -> list[str]:
    explicit_platform = os.environ.get("QT_QPA_PLATFORM", "").strip()
    if explicit_platform:
        return [explicit_platform]

    candidates: list[str] = []
    if os.environ.get("WAYLAND_DISPLAY"):
        candidates.extend(["wayland", "wayland-egl"])
    if os.environ.get("DISPLAY"):
        candidates.append("xcb")
    return candidates or ["xcb"]


def _run_bootstrap() -> int:
    print("QOV launcher: probing Qt window backends...", flush=True)
    for platform_name in _candidate_platforms():
        print(f"QOV launcher: trying QT_QPA_PLATFORM={platform_name}", flush=True)
        try:
            completed = subprocess.run(
                [sys.executable, __file__],
                cwd=PROJECT_ROOT,
                env=_child_environment(platform_name),
                check=False,
            )
        except KeyboardInterrupt:
            return 130
        if completed.returncode == -signal.SIGINT:
            return 130
        if completed.returncode not in (-signal.SIGABRT, 128 + signal.SIGABRT):
            # The window opened (or the app failed for a reason another plugin won't fix).
            return completed.returncode

    print(
        "QOV launcher: Qt could not open a desktop window.\n"
        "Try running one of these manually:\n"
        "  QT_QPA_PLATFORM=wayland python3 run_qov.py\n"
        "  QT_QPA_PLATFORM=xcb python3 run_qov.py",
        file=sys.stderr,
        flush=True,
    )
    return 1


def _run_app() -> int:
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))

    from quantum_orbital_visualizer.app import main

    return main()


if __name__ == "__main__":
    if os.environ.get(BOOTSTRAP_FLAG) == "1":
        raise SystemExit(_run_app())
    raise SystemExit(_run_bootstrap())
