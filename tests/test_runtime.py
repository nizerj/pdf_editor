"""Running as a PyInstaller binary (pdf_toolbox/runtime.py) and the self-test."""
import io
import sys

import pytest

from pdf_toolbox import detach, linux_libs, runtime, selftest


def test_source_mode_defaults():
    assert runtime.FROZEN is False
    assert runtime.bundle_dir() == runtime.SOURCE_DIR
    assert runtime.relaunch_command("main.py", ["--x"]) == [sys.executable, "main.py", "--x"]


@pytest.fixture
def frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime, "FROZEN", True)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(sys, "executable", "/opt/PDF-Toolbox/PDF-Toolbox")
    return tmp_path


def test_frozen_relaunch_runs_the_binary_itself(frozen):
    assert runtime.bundle_dir() == frozen
    assert runtime.relaunch_command("main.py", ["--x"]) == ["/opt/PDF-Toolbox/PDF-Toolbox", "--x"]


def test_frozen_detach_starts_an_independent_binary(frozen, monkeypatch):
    seen = {}

    class FakePopen:
        pid = 4321

        def __init__(self, cmd, env, **kwargs):
            seen.update(cmd=cmd, env=env, kwargs=kwargs)
            import os
            os.write(int(env[detach.READY_FD_ENV]), detach.READY_MESSAGE)

        def poll(self):
            return None

    monkeypatch.setattr(detach.subprocess, "Popen", FakePopen)
    monkeypatch.setenv("XDG_CACHE_HOME", str(frozen / "cache"))
    assert detach.launch_detached("main.py", ["--x"], timeout=5) == 0
    assert seen["cmd"] == ["/opt/PDF-Toolbox/PDF-Toolbox", "--x"]
    assert seen["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert seen["env"][detach.DETACHED_ENV] == "1"
    assert seen["kwargs"]["start_new_session"] is True


def test_frozen_finds_bundled_libxcb_cursor(frozen, monkeypatch):
    monkeypatch.setattr(linux_libs, "VENDOR_DIR", frozen / "no-venv-here")
    (frozen / "libxcb-cursor.so.0").write_bytes(b"")
    assert linux_libs._vendored("libxcb-cursor.so.0") == frozen / "libxcb-cursor.so.0"


def test_main_skips_dependency_check_in_binary(frozen, monkeypatch):
    import main
    monkeypatch.setattr(main.dependencies, "ensure_or_exit",
                        lambda *a: pytest.fail("a binary must not look for a venv"))
    monkeypatch.setattr(main.detach, "should_detach", lambda argv: True)
    monkeypatch.setattr(main.detach, "launch_detached", lambda script, argv: 0)
    monkeypatch.setattr(sys, "argv", ["PDF-Toolbox"])
    with pytest.raises(SystemExit) as done:
        main.main()
    assert done.value.code == 0


def test_self_test_passes_from_source():
    out = io.StringIO()
    assert selftest.run(out) == 0, out.getvalue()
    assert out.getvalue().count("  ok  ") == 7


def test_main_self_test_flag(monkeypatch):
    import main
    monkeypatch.setattr(main.dependencies, "ensure_or_exit", lambda *a: None)
    monkeypatch.setattr(selftest, "run", lambda: 0)
    monkeypatch.setattr(main.detach, "launch_detached", lambda *a: pytest.fail("self-test must not open the GUI"))
    monkeypatch.setattr(sys, "argv", ["main.py", "--self-test"])
    with pytest.raises(SystemExit) as done:
        main.main()
    assert done.value.code == 0
