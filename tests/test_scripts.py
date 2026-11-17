"""Shell entry points: run_start.sh runs setup -> tests -> app and stops at the first failure."""
import os
import shutil
import stat
import subprocess

import pytest

from pdf_toolbox import runtime

pytestmark = pytest.mark.skipif(os.name == "nt", reason="bash scripts")


def _stub(path, name, exit_code=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'#!/usr/bin/env bash\necho "{name} $*" >> "$(dirname "$0")/{"../../" if "bin" in str(path) else ""}calls.log"\nexit {exit_code}\n')
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


@pytest.fixture
def project(tmp_path):
    shutil.copy(runtime.SOURCE_DIR / "run_start.sh", tmp_path / "run_start.sh")

    def make(setup=0, tests=0, app=0):
        _stub(tmp_path / "setup.sh", "setup", setup)
        _stub(tmp_path / "run_tests.sh", "tests", tests)
        _stub(tmp_path / ".venv" / "bin" / "python", "python", app)
        return tmp_path
    return make


def _run(folder, *args):
    result = subprocess.run(["bash", str(folder / "run_start.sh"), *args], capture_output=True, text=True)
    log = (folder / "calls.log").read_text().splitlines() if (folder / "calls.log").exists() else []
    return result, log


def test_runs_all_steps_in_order(project):
    result, log = _run(project(), "--foreground")
    assert result.returncode == 0
    assert log == ["setup ", "tests -q", "python main.py --foreground"]
    assert "Step 3/3: Start PDF Toolbox" in result.stdout


@pytest.mark.parametrize("failing, expected_log", [
    ("setup", ["setup "]),
    ("tests", ["setup ", "tests -q"]),
    ("app", ["setup ", "tests -q", "python main.py"]),
])
def test_stops_at_first_failure(project, failing, expected_log):
    result, log = _run(project(**{failing: 3}))
    assert result.returncode == 3
    assert log == expected_log
    assert "failed (exit code 3). Stopping here." in result.stderr


def test_build_script_rejects_unknown_options():
    result = subprocess.run(["bash", str(runtime.SOURCE_DIR / "build.sh"), "--bogus"], capture_output=True, text=True)
    assert result.returncode == 2 and "usage" in result.stderr
