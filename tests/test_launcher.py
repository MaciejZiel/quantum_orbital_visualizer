import signal
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_qov  # noqa: E402


@pytest.fixture
def two_platforms(monkeypatch):
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("DISPLAY", ":0")


def fake_run(return_codes, tried, window_opened=False):
    def run(command, cwd, env, check):
        tried.append(env["QT_QPA_PLATFORM"])
        if window_opened:
            Path(env[run_qov.STARTED_FILE_ENV]).touch()
        code = return_codes[len(tried) - 1]
        if isinstance(code, BaseException):
            raise code
        return subprocess.CompletedProcess(command, code)

    return run


def test_platform_plugin_abort_tries_the_next_platform(monkeypatch, two_platforms) -> None:
    tried = []
    monkeypatch.setattr(run_qov.subprocess, "run", fake_run([-signal.SIGABRT, 0, 0], tried))
    assert run_qov._run_bootstrap() == 0
    assert tried == ["wayland", "wayland-egl"]


def test_app_error_is_not_retried_on_another_platform(monkeypatch, two_platforms) -> None:
    tried = []
    monkeypatch.setattr(run_qov.subprocess, "run", fake_run([1, 0, 0], tried))
    assert run_qov._run_bootstrap() == 1
    assert tried == ["wayland"]


def test_ctrl_c_stops_the_launcher(monkeypatch, two_platforms) -> None:
    tried = []
    monkeypatch.setattr(run_qov.subprocess, "run", fake_run([KeyboardInterrupt(), 0, 0], tried))
    assert run_qov._run_bootstrap() == 130
    assert tried == ["wayland"]


def test_child_killed_by_sigint_is_not_retried(monkeypatch, two_platforms) -> None:
    tried = []
    monkeypatch.setattr(run_qov.subprocess, "run", fake_run([-signal.SIGINT, 0, 0], tried))
    assert run_qov._run_bootstrap() == 130
    assert tried == ["wayland"]


def test_child_environment_does_not_force_software_gl(monkeypatch) -> None:
    monkeypatch.delenv("QT_OPENGL", raising=False)
    assert "QT_OPENGL" not in run_qov._child_environment("xcb")


def test_abort_after_the_window_opened_is_not_retried(monkeypatch, two_platforms) -> None:
    tried = []
    monkeypatch.setattr(
        run_qov.subprocess, "run", fake_run([-signal.SIGABRT, 0, 0], tried, window_opened=True)
    )
    assert run_qov._run_bootstrap() == -signal.SIGABRT
    assert tried == ["wayland"]
