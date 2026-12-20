"""Start-up dependency check (pdf_toolbox/dependencies.py)."""
import re
import subprocess
import sys

import pytest

from pdf_toolbox import dependencies as deps


def test_minimums_match_requirements_txt():
    """requirements.txt matches REQUIRED; pyproject.toml matches REQUIRED + TOOLS."""
    text = (deps.PROJECT_DIR / "requirements.txt").read_text()
    pinned = {name.lower(): ver for name, ver in re.findall(r"^([A-Za-z0-9_.-]+)>=([\d.]+)\s*$", text, re.M)}
    required = {r.dist.lower(): r.min_version for r in deps.REQUIRED}
    assert pinned == required

    toml_text = (deps.PROJECT_DIR / "pyproject.toml").read_text()
    toml_pinned = {
        name.lower(): ver
        for name, ver in re.findall(r'^\s*"([A-Za-z0-9_.-]+)>=([\d.]+)"', toml_text, re.M)
    }
    listed = {r.dist.lower(): r.min_version for r in deps.REQUIRED + deps.TOOLS}
    assert toml_pinned == listed


def test_tools_are_only_warnings(monkeypatch):
    monkeypatch.setattr(deps, "_has_module", lambda name: name != "PyInstaller")
    monkeypatch.setattr(deps, "_installed_version", lambda dist: "99")
    assert deps.check(platform="win32") == ([], [])
    problems, warnings = deps.check(platform="win32", include_tools=True)
    assert problems == []
    assert warnings == ["(dev tool) pyinstaller>=6.0.0: not installed (`import PyInstaller` fails)"]


def test_everything_installed_in_test_env():
    problems, _warnings = deps.check()
    assert problems == []


def test_reports_all_missing_at_once(monkeypatch):
    monkeypatch.setattr(deps, "_has_module", lambda name: name in ("pypdf", "fitz"))
    monkeypatch.setattr(deps, "_installed_version", lambda dist: "99.0")
    monkeypatch.setattr(deps, "_gtk_available", lambda: False)
    problems, _ = deps.check(platform="linux")
    text = "\n".join(problems)
    assert "PyMuPDF>=1.26.1: installed PyMuPDF is too old" in text
    assert "reportlab>=4.0.0: not installed" in text
    assert "pywebview>=6.0: not installed" in text
    assert "GUI backend" in text
    assert "pypdf" not in text
    assert "./setup.sh" in deps.report(problems, [])


def test_gui_backend_only_required_on_linux(monkeypatch):
    monkeypatch.setattr(deps, "_qt_binding", lambda: None)
    monkeypatch.setattr(deps, "_gtk_available", lambda: False)
    assert deps._check_gui_backend("win32") == ([], [])
    assert deps._check_gui_backend("darwin") == ([], [])
    assert deps._check_gui_backend("linux")[0]
    assert deps.pywebview_gui("win32") is None


def test_old_version_is_reported(monkeypatch):
    monkeypatch.setattr(deps, "_installed_version", lambda dist: "3.9.0" if dist == "pypdf" else "99")
    problems, _ = deps.check(platform="win32")
    assert problems == ["pypdf>=3.17.0: version 3.9.0 is too old"]


@pytest.mark.parametrize("installed,minimum,old", [
    ("1.24.0", "1.24.3", True), ("1.24.3", "1.24.3", False), ("4.4", "4.4.0", False),
    ("3.9.9", "3.17.0", True), ("2.0rc1", "1.24.3", False), ("1.26.1", "1.24.3", False),
])
def test_version_compare(installed, minimum, old):
    assert deps._too_old(installed, minimum) is old


class _Stop(Exception):
    """Raised instead of really exec-ing / exiting."""


@pytest.fixture
def start_up(monkeypatch, tmp_path):
    """Pretend a dependency is missing and record exec/exit instead of doing them.

    Returns (calls, set_venv): set_venv(exists, inside) fakes the project .venv.
    """
    calls = {}

    def fake_execv(exe, argv):
        calls["execv"] = argv
        raise _Stop

    def fake_exit(code=0):
        calls["exit"] = code
        raise _Stop

    venv = tmp_path / ".venv"
    exe = venv / "bin" / "python"
    monkeypatch.setattr(deps, "check", lambda: (["PyMuPDF>=1.26.1: not installed"], []))
    monkeypatch.setattr(deps.os, "execv", fake_execv)
    monkeypatch.setattr(deps.os, "name", "posix")
    monkeypatch.setattr(deps.sys, "exit", fake_exit)
    monkeypatch.setattr(deps, "VENV_DIR", venv)

    def set_venv(exists, inside=False):
        monkeypatch.setattr(deps, "venv_python", lambda venv_dir=venv: exe if exists else None)
        if inside:
            monkeypatch.setattr(deps.sys, "prefix", str(venv))
        return exe

    return calls, set_venv


def test_local_venv_is_used_first(start_up, monkeypatch):
    """With a .venv present the app restarts in it without checking the current Python."""
    calls, set_venv = start_up
    exe = set_venv(exists=True)
    monkeypatch.setattr(deps, "check", lambda: pytest.fail("current interpreter should not be checked"))
    with pytest.raises(_Stop):
        deps.ensure_or_exit("main.py", ["--x"])
    assert calls == {"execv": [str(exe), "main.py", "--x"]}


def test_exits_with_report_when_no_venv(start_up, capsys):
    calls, set_venv = start_up
    set_venv(exists=False)
    with pytest.raises(_Stop):
        deps.ensure_or_exit("main.py")
    assert calls == {"exit": 1}
    assert "PyMuPDF>=1.26.1: not installed" in capsys.readouterr().err


def test_no_restart_loop_inside_venv(start_up):
    calls, set_venv = start_up
    set_venv(exists=True, inside=True)
    with pytest.raises(_Stop):
        deps.ensure_or_exit("main.py")
    assert calls == {"exit": 1}


def test_main_does_not_import_gui_at_import_time():
    code = "import sys, main; print('pdf_toolbox.gui.api' in sys.modules, 'webview' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], cwd=deps.PROJECT_DIR,
                         capture_output=True, text=True, check=True).stdout.split()
    assert out == ["False", "False"]


def test_no_venv_and_nothing_missing_starts_normally(monkeypatch, capsys):
    monkeypatch.setattr(deps, "venv_python", lambda venv_dir=None: None)
    monkeypatch.setattr(deps, "check", lambda: ([], []))
    deps.ensure_or_exit("main.py")  # returns, no exit
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("preset,expected", [(None, "1"), ("0", "0")])
def test_main_disables_qtwebengine_sandbox_before_start(monkeypatch, preset, expected):
    import main
    if preset is None:
        monkeypatch.delenv("QTWEBENGINE_DISABLE_SANDBOX", raising=False)
    else:
        monkeypatch.setenv("QTWEBENGINE_DISABLE_SANDBOX", preset)
    seen = {}

    def fake_ensure(script, argv):
        # must already be set here, so a restart into .venv inherits it
        seen["value"] = deps.os.environ.get("QTWEBENGINE_DISABLE_SANDBOX")
        raise _Stop

    monkeypatch.setattr(main.dependencies, "ensure_or_exit", fake_ensure)
    with pytest.raises(_Stop):
        main.main()
    assert seen["value"] == expected
