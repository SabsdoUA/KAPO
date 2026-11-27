"""Run the Notifications service in a separate Django process."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def run_probe(*args):
    paths = (ROOT / "backend/notifications", ROOT / "packages/service-support")
    return subprocess.run(
        [sys.executable, str(Path(__file__).with_name("notification_probe.py")), *args],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=45,
    )


def test_notification_delivery_state_machine():
    result = run_probe()
    assert result.returncode == 0, result.stderr
    assert "notification delivery passed" in result.stdout


@pytest.mark.skipif(
    os.environ.get("KAPO_TEST_MAILPIT") != "1",
    reason="Set KAPO_TEST_MAILPIT=1 with the local Compose mail sink running",
)
def test_real_mailpit_capture():
    result = run_probe("--mailpit")
    assert result.returncode == 0, result.stderr
    assert "notification delivery passed" in result.stdout
